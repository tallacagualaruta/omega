from flask import Flask, render_template, request, jsonify, redirect, url_for, flash, send_file
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from datetime import datetime, date, timedelta
import json
import io
from functools import wraps
from reportlab.lib.pagesizes import letter, A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.units import inch, cm
from reportlab.pdfgen import canvas
from reportlab.lib.enums import TA_CENTER, TA_LEFT
import csv

from config import Config
from database import db, init_app
from models import Usuario, Paciente, Cita, Tratamiento, TratamientoPaciente, Pago, Gasto, Auditoria

app = Flask(__name__)
app.config.from_object(Config)

# Inicializar base de datos
init_app(app)

# Configurar Flask-Login
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

@login_manager.user_loader
def load_user(user_id):
    return Usuario.query.get(int(user_id))

# ========== DECORADORES DE PERMISOS ==========

def permiso_requerido(rol_requerido):
    def decorator(f):
        @wraps(f)
        @login_required
        def decorated_function(*args, **kwargs):
            if not current_user.tiene_permiso(rol_requerido):
                flash('No tiene permisos para acceder a esta función', 'error')
                return redirect(url_for('dashboard'))
            return f(*args, **kwargs)
        return decorated_function
    return decorator

# ========== FUNCIONES AUXILIARES ==========

def calcular_edad(fecha_nacimiento):
    hoy = date.today()
    edad = hoy.year - fecha_nacimiento.year
    if (hoy.month, hoy.day) < (fecha_nacimiento.month, fecha_nacimiento.day):
        edad -= 1
    return edad

def registrar_auditoria(usuario_id, accion, entidad, registro_id=None, descripcion='', 
                        datos_anteriores=None, datos_nuevos=None, ip_address=None):
    try:
        auditoria = Auditoria(
            usuario_id=usuario_id,
            accion=accion,
            entidad=entidad,
            registro_id=registro_id,
            descripcion=descripcion,
            datos_anteriores=json.dumps(datos_anteriores) if datos_anteriores else None,
            datos_nuevos=json.dumps(datos_nuevos) if datos_nuevos else None,
            ip_address=ip_address or request.remote_addr,
            user_agent=request.user_agent.string
        )
        db.session.add(auditoria)
        db.session.commit()
    except Exception as e:
        app.logger.error(f"Error registrando auditoría: {e}")

# ========== FILTROS DE PLANTILLAS ==========

@app.template_filter('calcular_edad')
def calcular_edad_filter(fecha_nacimiento):
    return calcular_edad(fecha_nacimiento)

@app.template_filter('format_currency')
def format_currency_filter(value):
    if value is None:
        value = 0
    return f"Bs {float(value):,.2f}"

@app.context_processor
def inject_now():
    return {'now': datetime.now()}

@app.context_processor
def inject_config():
    return dict(config=Config)

# ========== RUTAS DE AUTENTICACIÓN ==========

@app.route('/')
def index():
    if current_user.is_authenticated:
        if current_user.tiene_permiso('gerencial'):
            return redirect(url_for('dashboard_gerencial'))
        else:
            return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        usuario = Usuario.query.filter_by(username=username).first()
        
        if usuario and usuario.check_password(password) and usuario.activo:
            login_user(usuario)
            usuario.ultimo_acceso = datetime.utcnow()
            db.session.commit()
            
            registrar_auditoria(
                usuario_id=usuario.id,
                accion='login',
                entidad='usuario',
                registro_id=usuario.id,
                descripcion=f'Inicio de sesión exitoso',
                ip_address=request.remote_addr
            )
            
            next_page = request.args.get('next')
            return redirect(next_page) if next_page else redirect(url_for('index'))
        else:
            flash('Usuario o contraseña incorrectos', 'error')
    
    return render_template('auth/login.html')

@app.route('/logout')
@login_required
def logout():
    registrar_auditoria(
        usuario_id=current_user.id,
        accion='logout',
        entidad='usuario',
        registro_id=current_user.id,
        descripcion=f'Cierre de sesión',
        ip_address=request.remote_addr
    )
    
    logout_user()
    return redirect(url_for('login'))

# ========== DASHBOARDS ==========

@app.route('/dashboard')
@login_required
@permiso_requerido('operativo')
def dashboard():
    hoy = date.today()
    inicio_mes = date(hoy.year, hoy.month, 1)
    
    # Estadísticas para dashboard operativo
    citas_hoy = Cita.query.filter_by(fecha=hoy).count()
    citas_programadas = Cita.query.filter(
        Cita.fecha >= hoy,
        Cita.estado.in_(['programada', 'confirmada'])
    ).count()
    
    pacientes_total = Paciente.query.filter_by(activo=True).count()
    pacientes_nuevos_mes = Paciente.query.filter(
        Paciente.fecha_registro >= inicio_mes,
        Paciente.activo == True
    ).count()
    
    # Obtener ingresos de hoy
    ingresos_hoy = db.session.query(db.func.sum(Pago.monto)).filter(
        Pago.fecha == hoy
    ).scalar() or 0
    
    # Obtener datos para las tablas
    citas = Cita.query.filter(
        Cita.fecha >= hoy,
        Cita.estado.in_(['programada', 'confirmada'])
    ).order_by(Cita.fecha, Cita.hora).limit(5).all()
    
    pacientes = Paciente.query.filter_by(activo=True)\
        .order_by(Paciente.fecha_registro.desc())\
        .limit(5).all()
    
    return render_template('dashboard.html',
                          citas_hoy=citas_hoy,
                          citas_programadas=citas_programadas,
                          pacientes_total=pacientes_total,
                          pacientes_nuevos_mes=pacientes_nuevos_mes,
                          ingresos_hoy=ingresos_hoy,
                          citas=citas,
                          pacientes=pacientes,
                          hoy=hoy)

@app.route('/dashboard-gerencial')
@login_required
@permiso_requerido('gerencial')
def dashboard_gerencial():
    hoy = date.today()
    inicio_mes = date(hoy.year, hoy.month, 1)
    
    # Estadísticas financieras
    ingresos_mes = db.session.query(db.func.sum(Pago.monto)).filter(
        db.extract('year', Pago.fecha) == hoy.year,
        db.extract('month', Pago.fecha) == hoy.month
    ).scalar() or 0
    
    gastos_mes = db.session.query(db.func.sum(Gasto.monto)).filter(
        db.extract('year', Gasto.fecha) == hoy.year,
        db.extract('month', Gasto.fecha) == hoy.month
    ).scalar() or 0
    
    # Estadísticas de tratamientos
    tratamientos_mas_comunes = db.session.query(
        Tratamiento.nombre,
        db.func.count(TratamientoPaciente.id)
    ).join(TratamientoPaciente).filter(
        TratamientoPaciente.fecha_inicio >= inicio_mes
    ).group_by(Tratamiento.id).order_by(db.func.count(TratamientoPaciente.id).desc()).limit(5).all()
    
    # Últimos pagos
    ultimos_pagos = Pago.query.order_by(Pago.fecha.desc()).limit(5).all()
    
    # Obtener usuarios para auditoría
    usuarios = Usuario.query.filter_by(activo=True).all()
    
    return render_template('gerencial/dashboard_gerencial.html',
                          ingresos_mes=ingresos_mes,
                          gastos_mes=gastos_mes,
                          tratamientos_mas_comunes=tratamientos_mas_comunes,
                          ultimos_pagos=ultimos_pagos,
                          usuarios=usuarios)

# ========== MÓDULO PACIENTES ==========

@app.route('/pacientes')
@login_required
@permiso_requerido('operativo')
def gestion_pacientes():
    pacientes = Paciente.query.filter_by(activo=True).order_by(Paciente.apellido_paterno).all()
    return render_template('modulos/gestion.html', pacientes=pacientes)

@app.route('/api/pacientes', methods=['POST'])
@login_required
@permiso_requerido('operativo')
def api_pacientes_create():
    data = request.json
    
    # Validar CI único
    if Paciente.query.filter_by(ci=data['ci']).first():
        return jsonify({'error': 'El CI ya está registrado'}), 400
    
    try:
        fecha_nacimiento = datetime.strptime(data['fecha_nacimiento'], '%Y-%m-%d').date()
    except ValueError:
        return jsonify({'error': 'Formato de fecha inválido'}), 400
    
    paciente = Paciente(
        ci=data['ci'],
        expedido=data.get('expedido', 'LP'),
        nombre=data['nombre'],
        apellido_paterno=data['apellido_paterno'],
        apellido_materno=data.get('apellido_materno', ''),
        fecha_nacimiento=fecha_nacimiento,
        genero=data['genero'],
        telefono=data.get('telefono', ''),
        celular=data.get('celular', ''),
        email=data.get('email', ''),
        direccion=data.get('direccion', ''),
        ciudad=data.get('ciudad', 'La Paz'),
        ocupacion=data.get('ocupacion', ''),
        referencia=data.get('referencia', ''),
        contacto_emergencia_nombre=data.get('contacto_emergencia_nombre', ''),
        contacto_emergencia_telefono=data.get('contacto_emergencia_telefono', ''),
        contacto_emergencia_parentesco=data.get('contacto_emergencia_parentesco', ''),
        alergias=data.get('alergias', ''),
        enfermedades_cronicas=data.get('enfermedades_cronicas', ''),
        medicamentos_actuales=data.get('medicamentos_actuales', ''),
        seguro_medico=data.get('seguro_medico', ''),
        numero_seguro=data.get('numero_seguro', ''),
        usuario_id=current_user.id
    )
    
    try:
        db.session.add(paciente)
        db.session.commit()
        
        registrar_auditoria(
            usuario_id=current_user.id,
            accion='create',
            entidad='paciente',
            registro_id=paciente.id,
            descripcion=f'Creación de paciente {data["nombre"]} {data["apellido_paterno"]}',
            ip_address=request.remote_addr
        )
        
        return jsonify({'id': paciente.id, 'message': 'Paciente creado exitosamente'})
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/api/pacientes/<int:id>', methods=['GET', 'PUT', 'DELETE'])
@login_required
@permiso_requerido('operativo')
def api_paciente(id):
    paciente = Paciente.query.get_or_404(id)
    
    if request.method == 'GET':
        return jsonify({
            'id': paciente.id,
            'ci': paciente.ci,
            'expedido': paciente.expedido,
            'nombre': paciente.nombre,
            'apellido_paterno': paciente.apellido_paterno,
            'apellido_materno': paciente.apellido_materno or '',
            'fecha_nacimiento': paciente.fecha_nacimiento.strftime('%Y-%m-%d'),
            'genero': paciente.genero,
            'telefono': paciente.telefono or '',
            'celular': paciente.celular or '',
            'email': paciente.email or '',
            'direccion': paciente.direccion or '',
            'ciudad': paciente.ciudad,
            'ocupacion': paciente.ocupacion or '',
            'alergias': paciente.alergias or '',
            'enfermedades_cronicas': paciente.enfermedades_cronicas or ''
        })
    
    elif request.method == 'PUT':
        data = request.json
        
        # Guardar datos anteriores para auditoría
        datos_anteriores = {
            'ci': paciente.ci,
            'nombre': paciente.nombre,
            'apellido_paterno': paciente.apellido_paterno,
            'email': paciente.email,
            'celular': paciente.celular
        }
        
        # Verificar que el CI no esté duplicado
        if 'ci' in data and data['ci'] != paciente.ci:
            if Paciente.query.filter_by(ci=data['ci']).first():
                return jsonify({'error': 'El CI ya está registrado'}), 400
        
        # Actualizar campos
        update_fields = ['ci', 'expedido', 'nombre', 'apellido_paterno', 'apellido_materno',
                        'telefono', 'celular', 'email', 'direccion', 'ciudad', 'ocupacion',
                        'referencia', 'contacto_emergencia_nombre', 'contacto_emergencia_telefono',
                        'contacto_emergencia_parentesco', 'alergias', 'enfermedades_cronicas',
                        'medicamentos_actuales', 'seguro_medico', 'numero_seguro', 'genero']
        
        for field in update_fields:
            if field in data:
                setattr(paciente, field, data[field] or '')
        
        if 'fecha_nacimiento' in data:
            try:
                paciente.fecha_nacimiento = datetime.strptime(data['fecha_nacimiento'], '%Y-%m-%d').date()
            except ValueError:
                return jsonify({'error': 'Formato de fecha inválido'}), 400
        
        try:
            db.session.commit()
            
            registrar_auditoria(
                usuario_id=current_user.id,
                accion='update',
                entidad='paciente',
                registro_id=paciente.id,
                descripcion=f'Actualización de paciente {paciente.nombre} {paciente.apellido_paterno}',
                datos_anteriores=datos_anteriores,
                datos_nuevos={
                    'ci': paciente.ci,
                    'nombre': paciente.nombre,
                    'apellido_paterno': paciente.apellido_paterno,
                    'email': paciente.email,
                    'celular': paciente.celular
                },
                ip_address=request.remote_addr
            )
            
            return jsonify({'message': 'Paciente actualizado exitosamente'})
        except Exception as e:
            db.session.rollback()
            return jsonify({'error': str(e)}), 500
    
    elif request.method == 'DELETE':
        # Guardar datos para auditoría
        datos_anteriores = {
            'ci': paciente.ci,
            'nombre': paciente.nombre,
            'apellido_paterno': paciente.apellido_paterno
        }
        
        # Desactivar en lugar de eliminar
        paciente.activo = False
        db.session.commit()
        
        registrar_auditoria(
            usuario_id=current_user.id,
            accion='delete',
            entidad='paciente',
            registro_id=paciente.id,
            descripcion=f'Desactivación de paciente {paciente.nombre} {paciente.apellido_paterno}',
            datos_anteriores=datos_anteriores,
            ip_address=request.remote_addr
        )
        
        return jsonify({'message': 'Paciente desactivado exitosamente'})

@app.route('/api/pacientes/<int:id>/activar', methods=['PUT'])
@login_required
@permiso_requerido('admin')
def activar_paciente(id):
    paciente = Paciente.query.get_or_404(id)
    paciente.activo = True
    db.session.commit()
    
    registrar_auditoria(
        usuario_id=current_user.id,
        accion='update',
        entidad='paciente',
        registro_id=paciente.id,
        descripcion=f'Activación de paciente {paciente.nombre} {paciente.apellido_paterno}',
        ip_address=request.remote_addr
    )
    
    return jsonify({'message': 'Paciente activado exitosamente'})

# ========== MÓDULO CITAS ==========

@app.route('/citas')
@login_required
@permiso_requerido('operativo')
def gestion_citas():
    hoy = date.today()
    citas = Cita.query.filter(
        Cita.fecha >= hoy,
        Cita.estado.in_(['programada', 'confirmada'])
    ).order_by(Cita.fecha, Cita.hora).all()
    
    pacientes = Paciente.query.filter_by(activo=True).all()
    
    return render_template('modulos/gestion_citas.html', 
                          citas=citas, 
                          pacientes=pacientes,
                          hoy=hoy)

@app.route('/api/citas', methods=['GET', 'POST'])
@login_required
@permiso_requerido('operativo')
def api_citas():
    if request.method == 'POST':
        data = request.json
        
        # Verificar disponibilidad
        try:
            fecha_cita = datetime.strptime(data['fecha'], '%Y-%m-%d').date()
            hora_cita = datetime.strptime(data['hora'], '%H:%M').time()
        except ValueError:
            return jsonify({'error': 'Formato de fecha u hora inválido'}), 400
        
        # Verificar si ya existe cita en ese horario para el mismo profesional
        cita_existente = Cita.query.filter_by(
            fecha=fecha_cita,
            hora=hora_cita,
            usuario_id=current_user.id
        ).first()
        
        if cita_existente:
            return jsonify({'error': 'Ya existe una cita programada en ese horario'}), 400
        
        cita = Cita(
            paciente_id=data['paciente_id'],
            usuario_id=current_user.id,
            fecha=fecha_cita,
            hora=hora_cita,
            duracion=data.get('duracion', 30),
            tipo_cita=data['tipo_cita'],
            estado=data.get('estado', 'programada'),
            motivo=data['motivo'],
            monto=data.get('monto', 0)
        )
        
        try:
            db.session.add(cita)
            db.session.commit()
            
            paciente = Paciente.query.get(data['paciente_id'])
            registrar_auditoria(
                usuario_id=current_user.id,
                accion='create',
                entidad='cita',
                registro_id=cita.id,
                descripcion=f'Creación de cita para paciente {paciente.nombre} {paciente.apellido_paterno}',
                ip_address=request.remote_addr
            )
            
            return jsonify({'id': cita.id, 'message': 'Cita creada exitosamente'})
        except Exception as e:
            db.session.rollback()
            return jsonify({'error': str(e)}), 500
    
    # GET - Listar citas con filtros
    fecha = request.args.get('fecha')
    estado = request.args.get('estado')
    paciente_id = request.args.get('paciente_id')
    
    query = Cita.query.join(Paciente)
    
    if fecha:
        try:
            fecha_obj = datetime.strptime(fecha, '%Y-%m-%d').date()
            query = query.filter_by(fecha=fecha_obj)
        except ValueError:
            return jsonify({'error': 'Formato de fecha inválido'}), 400
    
    if estado:
        query = query.filter_by(estado=estado)
    
    if paciente_id:
        query = query.filter_by(paciente_id=int(paciente_id))
    
    citas = query.order_by(Cita.fecha, Cita.hora).all()
    
    return jsonify([{
        'id': c.id,
        'paciente': f'{c.paciente.nombre} {c.paciente.apellido_paterno}',
        'paciente_id': c.paciente_id,
        'fecha': c.fecha.strftime('%Y-%m-%d'),
        'hora': c.hora.strftime('%H:%M'),
        'tipo_cita': c.tipo_cita,
        'estado': c.estado,
        'motivo': c.motivo[:50] + ('...' if len(c.motivo) > 50 else ''),
        'duracion': c.duracion
    } for c in citas])

@app.route('/api/citas/<int:id>', methods=['GET', 'PUT', 'DELETE'])
@login_required
@permiso_requerido('operativo')
def api_cita(id):
    cita = Cita.query.get_or_404(id)
    
    if request.method == 'GET':
        return jsonify({
            'id': cita.id,
            'paciente_id': cita.paciente_id,
            'paciente': f'{cita.paciente.nombre} {cita.paciente.apellido_paterno}',
            'fecha': cita.fecha.strftime('%Y-%m-%d'),
            'hora': cita.hora.strftime('%H:%M'),
            'duracion': cita.duracion,
            'tipo_cita': cita.tipo_cita,
            'estado': cita.estado,
            'motivo': cita.motivo,
            'diagnostico': cita.diagnostico or '',
            'tratamiento_recomendado': cita.tratamiento_recomendado or '',
            'observaciones': cita.observaciones or '',
            'monto': cita.monto or 0
        })
    
    elif request.method == 'PUT':
        data = request.json
        
        # Guardar datos anteriores para auditoría
        datos_anteriores = {
            'fecha': cita.fecha.strftime('%Y-%m-%d'),
            'hora': cita.hora.strftime('%H:%M'),
            'estado': cita.estado,
            'motivo': cita.motivo
        }
        
        # Actualizar campos
        if 'fecha' in data:
            try:
                cita.fecha = datetime.strptime(data['fecha'], '%Y-%m-%d').date()
            except ValueError:
                return jsonify({'error': 'Formato de fecha inválido'}), 400
        
        if 'hora' in data:
            try:
                cita.hora = datetime.strptime(data['hora'], '%H:%M').time()
            except ValueError:
                return jsonify({'error': 'Formato de hora inválido'}), 400
        
        update_fields = ['duracion', 'tipo_cita', 'estado', 'motivo', 'diagnostico',
                        'tratamiento_recomendado', 'observaciones', 'monto']
        
        for field in update_fields:
            if field in data:
                setattr(cita, field, data[field] or '')
        
        if 'paciente_id' in data:
            cita.paciente_id = data['paciente_id']
        
        try:
            cita.fecha_actualizacion = datetime.utcnow()
            db.session.commit()
            
            registrar_auditoria(
                usuario_id=current_user.id,
                accion='update',
                entidad='cita',
                registro_id=cita.id,
                descripcion=f'Actualización de cita ID {cita.id}',
                datos_anteriores=datos_anteriores,
                datos_nuevos={
                    'fecha': cita.fecha.strftime('%Y-%m-%d'),
                    'hora': cita.hora.strftime('%H:%M'),
                    'estado': cita.estado,
                    'motivo': cita.motivo
                },
                ip_address=request.remote_addr
            )
            
            return jsonify({'message': 'Cita actualizada exitosamente'})
        except Exception as e:
            db.session.rollback()
            return jsonify({'error': str(e)}), 500
    
    elif request.method == 'DELETE':
        # Guardar datos para auditoría
        datos_anteriores = {
            'fecha': cita.fecha.strftime('%Y-%m-%d'),
            'hora': cita.hora.strftime('%H:%M'),
            'paciente': f'{cita.paciente.nombre} {cita.paciente.apellido_paterno}'
        }
        
        try:
            db.session.delete(cita)
            db.session.commit()
            
            registrar_auditoria(
                usuario_id=current_user.id,
                accion='delete',
                entidad='cita',
                registro_id=id,
                descripcion=f'Eliminación de cita ID {id}',
                datos_anteriores=datos_anteriores,
                ip_address=request.remote_addr
            )
            
            return jsonify({'message': 'Cita eliminada exitosamente'})
        except Exception as e:
            db.session.rollback()
            return jsonify({'error': str(e)}), 500

# ========== MÓDULO TRATAMIENTOS ==========

@app.route('/tratamientos')
@login_required
@permiso_requerido('operativo')
def gestion_tratamientos():
    tratamientos = Tratamiento.query.filter_by(activo=True).all()
    categorias = db.session.query(Tratamiento.categoria).distinct().all()
    pacientes = Paciente.query.filter_by(activo=True).all()
    
    return render_template('modulos/gestion_tratamientos.html',
                          tratamientos=tratamientos,
                          categorias=[c[0] for c in categorias],
                          pacientes=pacientes)

@app.route('/api/tratamientos', methods=['GET', 'POST'])
@login_required
@permiso_requerido('operativo')
def api_tratamientos():
    if request.method == 'POST':
        data = request.json
        
        # Validar código único
        if Tratamiento.query.filter_by(codigo=data['codigo']).first():
            return jsonify({'error': 'El código ya existe'}), 400
        
        try:
            tratamiento = Tratamiento(
                codigo=data['codigo'],
                nombre=data['nombre'],
                descripcion=data.get('descripcion', ''),
                categoria=data['categoria'],
                precio=float(data['precio']),
                duracion_estimada=data.get('duracion_estimada'),
                material_requerido=data.get('material_requerido', ''),
                instrucciones=data.get('instrucciones', '')
            )
            
            db.session.add(tratamiento)
            db.session.commit()
            
            registrar_auditoria(
                usuario_id=current_user.id,
                accion='create',
                entidad='tratamiento',
                registro_id=tratamiento.id,
                descripcion=f'Creación de tratamiento {data["codigo"]} - {data["nombre"]}',
                ip_address=request.remote_addr
            )
            
            return jsonify({'id': tratamiento.id, 'message': 'Tratamiento creado exitosamente'})
        except Exception as e:
            db.session.rollback()
            return jsonify({'error': str(e)}), 500
    
    # GET - Listar tratamientos
    categoria = request.args.get('categoria')
    
    query = Tratamiento.query.filter_by(activo=True)
    
    if categoria:
        query = query.filter_by(categoria=categoria)
    
    tratamientos = query.order_by(Tratamiento.categoria, Tratamiento.nombre).all()
    
    return jsonify([{
        'id': t.id,
        'codigo': t.codigo,
        'nombre': t.nombre,
        'categoria': t.categoria,
        'precio': t.precio,
        'duracion_estimada': t.duracion_estimada,
        'descripcion': t.descripcion
    } for t in tratamientos])

@app.route('/api/tratamientos/<int:id>', methods=['GET', 'PUT'])
@login_required
@permiso_requerido('operativo')
def api_tratamiento(id):
    tratamiento = Tratamiento.query.get_or_404(id)
    
    if request.method == 'GET':
        return jsonify({
            'id': tratamiento.id,
            'codigo': tratamiento.codigo,
            'nombre': tratamiento.nombre,
            'categoria': tratamiento.categoria,
            'precio': tratamiento.precio,
            'duracion_estimada': tratamiento.duracion_estimada,
            'descripcion': tratamiento.descripcion or '',
            'material_requerido': tratamiento.material_requerido or '',
            'instrucciones': tratamiento.instrucciones or ''
        })
    
    elif request.method == 'PUT':
        data = request.json
        
        # Guardar datos anteriores para auditoría
        datos_anteriores = {
            'codigo': tratamiento.codigo,
            'nombre': tratamiento.nombre,
            'precio': tratamiento.precio
        }
        
        # Actualizar campos
        update_fields = ['codigo', 'nombre', 'descripcion', 'categoria', 'precio',
                        'duracion_estimada', 'material_requerido', 'instrucciones']
        
        for field in update_fields:
            if field in data:
                setattr(tratamiento, field, data[field] or '')
        
        try:
            db.session.commit()
            
            registrar_auditoria(
                usuario_id=current_user.id,
                accion='update',
                entidad='tratamiento',
                registro_id=tratamiento.id,
                descripcion=f'Actualización de tratamiento {tratamiento.codigo} - {tratamiento.nombre}',
                datos_anteriores=datos_anteriores,
                datos_nuevos={
                    'codigo': tratamiento.codigo,
                    'nombre': tratamiento.nombre,
                    'precio': tratamiento.precio
                },
                ip_address=request.remote_addr
            )
            
            return jsonify({'message': 'Tratamiento actualizado exitosamente'})
        except Exception as e:
            db.session.rollback()
            return jsonify({'error': str(e)}), 500

@app.route('/api/tratamientos/<int:id>/desactivar', methods=['PUT'])
@login_required
@permiso_requerido('admin')
def desactivar_tratamiento(id):
    tratamiento = Tratamiento.query.get_or_404(id)
    tratamiento.activo = False
    db.session.commit()
    
    registrar_auditoria(
        usuario_id=current_user.id,
        accion='update',
        entidad='tratamiento',
        registro_id=tratamiento.id,
        descripcion=f'Desactivación de tratamiento {tratamiento.codigo} - {tratamiento.nombre}',
        ip_address=request.remote_addr
    )
    
    return jsonify({'message': 'Tratamiento desactivado exitosamente'})

@app.route('/api/tratamientos/<int:id>/activar', methods=['PUT'])
@login_required
@permiso_requerido('admin')
def activar_tratamiento(id):
    tratamiento = Tratamiento.query.get_or_404(id)
    tratamiento.activo = True
    db.session.commit()
    
    registrar_auditoria(
        usuario_id=current_user.id,
        accion='update',
        entidad='tratamiento',
        registro_id=tratamiento.id,
        descripcion=f'Activación de tratamiento {tratamiento.codigo} - {tratamiento.nombre}',
        ip_address=request.remote_addr
    )
    
    return jsonify({'message': 'Tratamiento activado exitosamente'})

@app.route('/api/tratamientos-pacientes', methods=['POST'])
@login_required
@permiso_requerido('operativo')
def api_tratamientos_pacientes():
    data = request.json
    
    # Validar datos requeridos
    required_fields = ['paciente_id', 'tratamiento_id', 'fecha_inicio', 'monto']
    for field in required_fields:
        if field not in data or not data[field]:
            return jsonify({'error': f'El campo {field} es requerido'}), 400
    
    try:
        # Verificar que el paciente existe
        paciente = Paciente.query.get(data['paciente_id'])
        if not paciente:
            return jsonify({'error': 'Paciente no encontrado'}), 404
        
        # Verificar que el tratamiento existe
        tratamiento = Tratamiento.query.get(data['tratamiento_id'])
        if not tratamiento:
            return jsonify({'error': 'Tratamiento no encontrado'}), 404
        
        tratamiento_paciente = TratamientoPaciente(
            paciente_id=data['paciente_id'],
            tratamiento_id=data['tratamiento_id'],
            fecha_inicio=datetime.strptime(data['fecha_inicio'], '%Y-%m-%d').date(),
            diente=data.get('diente', ''),
            cara_dental=data.get('cara_dental', ''),
            observaciones=data.get('observaciones', ''),
            monto=float(data['monto'])
        )
        
        db.session.add(tratamiento_paciente)
        db.session.commit()
        
        registrar_auditoria(
            usuario_id=current_user.id,
            accion='create',
            entidad='tratamiento_paciente',
            registro_id=tratamiento_paciente.id,
            descripcion=f'Asignación de tratamiento {tratamiento.nombre} a paciente {paciente.nombre}',
            ip_address=request.remote_addr
        )
        
        return jsonify({'id': tratamiento_paciente.id, 'message': 'Tratamiento asignado exitosamente'})
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/api/pacientes/<int:id>/tratamientos')
@login_required
@permiso_requerido('operativo')
def tratamientos_paciente(id):
    tratamientos = TratamientoPaciente.query.filter_by(paciente_id=id).all()
    return jsonify([{
        'id': t.id,
        'tratamiento_id': t.tratamiento_id,
        'nombre': t.tratamiento.nombre if t.tratamiento else 'Tratamiento no encontrado',
        'monto': t.monto,
        'monto_pagado': t.monto_pagado,
        'monto_pendiente': t.monto - t.monto_pagado,
        'estado': t.estado,
        'fecha_inicio': t.fecha_inicio.strftime('%Y-%m-%d') if t.fecha_inicio else ''
    } for t in tratamientos])

# ========== MÓDULO FINANZAS ==========

@app.route('/finanzas')
@login_required
@permiso_requerido('gerencial')
def gestion_finanzas():
    hoy = date.today()
    inicio_mes = date(hoy.year, hoy.month, 1)
    
    ingresos_mes = Pago.query.filter(Pago.fecha >= inicio_mes).all()
    gastos_mes = Gasto.query.filter(Gasto.fecha >= inicio_mes).all()
    
    total_ingresos = sum(p.monto for p in ingresos_mes)
    total_gastos = sum(g.monto for g in gastos_mes)
    
    pacientes = Paciente.query.filter_by(activo=True).all()
    
    return render_template('modulos/gestion_finanzas.html',
                          ingresos=ingresos_mes,
                          gastos=gastos_mes,
                          total_ingresos=total_ingresos,
                          total_gastos=total_gastos,
                          hoy=hoy,
                          pacientes=pacientes)

@app.route('/api/finanzas/pagos', methods=['POST'])
@login_required
@permiso_requerido('gerencial')
def api_pagos_create():
    data = request.json
    
    required_fields = ['paciente_id', 'tratamiento_id', 'fecha', 'monto', 'metodo_pago']
    for field in required_fields:
        if field not in data or not data[field]:
            return jsonify({'error': f'El campo {field} es requerido'}), 400
    
    try:
        pago = Pago(
            paciente_id=data['paciente_id'],
            tratamiento_id=data['tratamiento_id'],
            fecha=datetime.strptime(data['fecha'], '%Y-%m-%d').date(),
            monto=float(data['monto']),
            metodo_pago=data['metodo_pago'],
            numero_comprobante=data.get('numero_comprobante', ''),
            banco=data.get('banco', ''),
            observaciones=data.get('observaciones', ''),
            usuario_id=current_user.id
        )
        
        # Actualizar monto pagado en el tratamiento del paciente
        tratamiento_paciente = TratamientoPaciente.query.get(data['tratamiento_id'])
        if tratamiento_paciente:
            tratamiento_paciente.monto_pagado += float(data['monto'])
        
        db.session.add(pago)
        db.session.commit()
        
        paciente = Paciente.query.get(data['paciente_id'])
        registrar_auditoria(
            usuario_id=current_user.id,
            accion='create',
            entidad='pago',
            registro_id=pago.id,
            descripcion=f'Registro de pago de Bs {data["monto"]} del paciente {paciente.nombre}',
            ip_address=request.remote_addr
        )
        
        return jsonify({'id': pago.id, 'message': 'Pago registrado exitosamente'})
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/api/finanzas/gastos', methods=['POST'])
@login_required
@permiso_requerido('gerencial')
def api_gastos_create():
    data = request.json
    
    required_fields = ['fecha', 'categoria', 'descripcion', 'monto']
    for field in required_fields:
        if field not in data or not data[field]:
            return jsonify({'error': f'El campo {field} es requerido'}), 400
    
    try:
        gasto = Gasto(
            fecha=datetime.strptime(data['fecha'], '%Y-%m-%d').date(),
            categoria=data['categoria'],
            descripcion=data['descripcion'],
            proveedor=data.get('proveedor', ''),
            numero_factura=data.get('numero_factura', ''),
            monto=float(data['monto']),
            metodo_pago=data.get('metodo_pago', 'efectivo'),
            observaciones=data.get('observaciones', ''),
            usuario_id=current_user.id
        )
        
        db.session.add(gasto)
        db.session.commit()
        
        registrar_auditoria(
            usuario_id=current_user.id,
            accion='create',
            entidad='gasto',
            registro_id=gasto.id,
            descripcion=f'Registro de gasto de Bs {data["monto"]} - {data["descripcion"]}',
            ip_address=request.remote_addr
        )
        
        return jsonify({'id': gasto.id, 'message': 'Gasto registrado exitosamente'})
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

# ========== MÓDULO GERENCIAL ==========

@app.route('/gerencial/estadisticas')
@login_required
@permiso_requerido('gerencial')
def estadisticas():
    hoy = date.today()
    inicio_anio = date(hoy.year, 1, 1)
    
    # Ingresos por mes
    ingresos_por_mes = db.session.query(
        db.extract('month', Pago.fecha).label('mes'),
        db.func.sum(Pago.monto).label('total')
    ).filter(
        db.extract('year', Pago.fecha) == hoy.year
    ).group_by('mes').order_by('mes').all()
    
    # Tratamientos más solicitados
    tratamientos_populares = db.session.query(
        Tratamiento.nombre,
        db.func.count(TratamientoPaciente.id).label('cantidad'),
        db.func.sum(TratamientoPaciente.monto).label('ingresos')
    ).join(TratamientoPaciente).filter(
        TratamientoPaciente.fecha_inicio >= inicio_anio
    ).group_by(Tratamiento.id).order_by(db.func.count(TratamientoPaciente.id).desc()).limit(10).all()
    
    return render_template('gerencial/estadisticas.html',
                          ingresos_por_mes=ingresos_por_mes,
                          tratamientos_populares=tratamientos_populares,
                          anio_actual=hoy.year)

@app.route('/gerencial/auditoria')
@login_required
@permiso_requerido('gerencial')
def auditoria():
    usuarios = Usuario.query.filter_by(activo=True).all()
    return render_template('gerencial/auditoria.html', usuarios=usuarios)

@app.route('/gerencial/reportes')
@login_required
@permiso_requerido('gerencial')
def reportes():
    usuarios = Usuario.query.filter_by(activo=True).all()
    return render_template('gerencial/reportes.html', usuarios=usuarios)

@app.route('/gerencial/register', methods=['GET', 'POST'])
@login_required
@permiso_requerido('admin')
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        nombre = request.form.get('nombre_completo')
        password = request.form.get('password')
        rol = request.form.get('rol')
        
        if Usuario.query.filter_by(username=username).first():
            flash('El nombre de usuario ya existe', 'error')
        elif Usuario.query.filter_by(email=email).first():
            flash('El correo electrónico ya está registrado', 'error')
        else:
            usuario = Usuario(
                username=username,
                email=email,
                nombre_completo=nombre,
                rol=rol
            )
            usuario.set_password(password)
            db.session.add(usuario)
            db.session.commit()
            
            registrar_auditoria(
                usuario_id=current_user.id,
                accion='create',
                entidad='usuario',
                registro_id=usuario.id,
                descripcion=f'Creación de usuario {username} con rol {rol}',
                ip_address=request.remote_addr
            )
            
            flash('Usuario registrado exitosamente', 'success')
            return redirect(url_for('dashboard_gerencial'))
    
    return render_template('auth/register.html', roles=Config.ROLES)

# ========== REPORTES PDF ==========

@app.route('/api/reportes/financiero-pdf')
@login_required
@permiso_requerido('gerencial')
def reporte_financiero_pdf():
    fecha_inicio = request.args.get('fecha_inicio', date.today().replace(day=1).isoformat())
    fecha_fin = request.args.get('fecha_fin', date.today().isoformat())
    
    try:
        fecha_inicio_dt = datetime.strptime(fecha_inicio, '%Y-%m-%d').date()
        fecha_fin_dt = datetime.strptime(fecha_fin, '%Y-%m-%d').date()
    except ValueError:
        return jsonify({'error': 'Formato de fecha inválido'}), 400
    
    # Obtener datos
    pagos = Pago.query.filter(
        Pago.fecha >= fecha_inicio_dt,
        Pago.fecha <= fecha_fin_dt
    ).all()
    
    gastos = Gasto.query.filter(
        Gasto.fecha >= fecha_inicio_dt,
        Gasto.fecha <= fecha_fin_dt
    ).all()
    
    # Crear PDF
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter)
    elements = []
    
    styles = getSampleStyleSheet()
    
    # Estilo personalizado para el título
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Title'],
        fontSize=18,
        alignment=TA_CENTER,
        spaceAfter=30
    )
    
    # Título
    elements.append(Paragraph(f"REPORTE FINANCIERO - {Config.CLINICA_NOMBRE}", title_style))
    elements.append(Paragraph(f"Período: {fecha_inicio} a {fecha_fin}", styles['Normal']))
    elements.append(Spacer(1, 20))
    
    # Datos del consultorio
    elements.append(Paragraph(f"<b>Consultorio:</b> {Config.CLINICA_NOMBRE}", styles['Normal']))
    elements.append(Paragraph(f"<b>Dirección:</b> {Config.CLINICA_DIRECCION}", styles['Normal']))
    elements.append(Paragraph(f"<b>Teléfono:</b> {Config.CLINICA_TELEFONO}", styles['Normal']))
    elements.append(Spacer(1, 20))
    
    # Ingresos
    elements.append(Paragraph("INGRESOS", styles['Heading2']))
    data_ingresos = [['Fecha', 'Paciente', 'Tratamiento', 'Monto (Bs)']]
    total_ingresos = 0
    
    for pago in pagos:
        tratamiento_nombre = pago.tratamiento.tratamiento.nombre if pago.tratamiento and pago.tratamiento.tratamiento else 'General'
        data_ingresos.append([
            pago.fecha.strftime('%d/%m/%Y'),
            f'{pago.paciente.nombre} {pago.paciente.apellido_paterno}',
            tratamiento_nombre[:30],
            f"{pago.monto:,.2f}"
        ])
        total_ingresos += pago.monto
    
    if pagos:
        table_ingresos = Table(data_ingresos, colWidths=[80, 150, 150, 80])
        table_ingresos.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4F81BD')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 10),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#DCE6F1')),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
        ]))
        elements.append(table_ingresos)
    else:
        elements.append(Paragraph("No hay registros de ingresos en este período", styles['Normal']))
    
    elements.append(Paragraph(f"<b>Total Ingresos:</b> Bs {total_ingresos:,.2f}", styles['Heading3']))
    elements.append(Spacer(1, 20))
    
    # Gastos
    elements.append(Paragraph("GASTOS", styles['Heading2']))
    data_gastos = [['Fecha', 'Categoría', 'Descripción', 'Monto (Bs)']]
    total_gastos = 0
    
    for gasto in gastos:
        data_gastos.append([
            gasto.fecha.strftime('%d/%m/%Y'),
            gasto.categoria,
            gasto.descripcion[:30],
            f"{gasto.monto:,.2f}"
        ])
        total_gastos += gasto.monto
    
    if gastos:
        table_gastos = Table(data_gastos, colWidths=[80, 100, 150, 80])
        table_gastos.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#C0504D')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 10),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#F2DCDB')),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
        ]))
        elements.append(table_gastos)
    else:
        elements.append(Paragraph("No hay registros de gastos en este período", styles['Normal']))
    
    elements.append(Paragraph(f"<b>Total Gastos:</b> Bs {total_gastos:,.2f}", styles['Heading3']))
    elements.append(Spacer(1, 20))
    
    # Resumen
    elements.append(Paragraph("RESUMEN FINANCIERO", styles['Heading2']))
    balance = total_ingresos - total_gastos
    data_resumen = [
        ['Concepto', 'Monto (Bs)'],
        ['Total Ingresos', f"{total_ingresos:,.2f}"],
        ['Total Gastos', f"{total_gastos:,.2f}"],
        ['Balance Neto', f"{balance:,.2f}"]
    ]
    
    table_resumen = Table(data_resumen, colWidths=[300, 100])
    table_resumen.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#9BBB59')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 12),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (0, 2), colors.HexColor('#EBF1DE')),
        ('BACKGROUND', (1, 1), (1, 2), colors.HexColor('#EBF1DE')),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
        ('BACKGROUND', (0, 3), (-1, 3), colors.HexColor('#FFFF99')),
        ('FONTNAME', (0, 3), (-1, 3), 'Helvetica-Bold'),
        ('TEXTCOLOR', (-1, 3), (-1, 3), colors.green if balance >= 0 else colors.red),
    ]))
    
    elements.append(table_resumen)
    elements.append(Spacer(1, 20))
    
    # Fecha de generación
    elements.append(Paragraph(f"<i>Generado el: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}</i>", styles['Normal']))
    
    # Construir PDF
    doc.build(elements)
    buffer.seek(0)
    
    return send_file(
        buffer,
        mimetype='application/pdf',
        as_attachment=True,
        download_name=f'reporte_financiero_{fecha_inicio}_{fecha_fin}.pdf'
    )

@app.route('/api/auditoria/exportar-pdf')
@login_required
@permiso_requerido('gerencial')
def exportar_auditoria_pdf():
    usuario_id = request.args.get('usuario')
    accion = request.args.get('accion')
    entidad = request.args.get('entidad')
    fecha_inicio = request.args.get('fecha_inicio')
    fecha_fin = request.args.get('fecha_fin')
    
    query = Auditoria.query.join(Usuario)
    
    if usuario_id:
        query = query.filter(Auditoria.usuario_id == usuario_id)
    if accion:
        query = query.filter(Auditoria.accion == accion)
    if entidad:
        query = query.filter(Auditoria.entidad == entidad)
    if fecha_inicio:
        try:
            fecha_inicio_dt = datetime.strptime(fecha_inicio, '%Y-%m-%d')
            query = query.filter(Auditoria.fecha_hora >= fecha_inicio_dt)
        except ValueError:
            pass
    if fecha_fin:
        try:
            fecha_fin_dt = datetime.strptime(fecha_fin + ' 23:59:59', '%Y-%m-%d %H:%M:%S')
            query = query.filter(Auditoria.fecha_hora <= fecha_fin_dt)
        except ValueError:
            pass
    
    registros = query.order_by(Auditoria.fecha_hora.desc()).all()
    
    # Crear PDF
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4)
    elements = []
    
    styles = getSampleStyleSheet()
    
    # Título
    title_style = ParagraphStyle(
        'AuditoriaTitle',
        parent=styles['Title'],
        fontSize=16,
        alignment=TA_CENTER,
        spaceAfter=20
    )
    
    elements.append(Paragraph(f"REPORTE DE AUDITORÍA - {Config.CLINICA_NOMBRE}", title_style))
    elements.append(Paragraph(f"Generado el: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}", styles['Normal']))
    
    # Información de filtros
    if usuario_id or accion or entidad or fecha_inicio or fecha_fin:
        elements.append(Paragraph("<b>Filtros aplicados:</b>", styles['Normal']))
        filter_info = []
        if usuario_id:
            usuario = Usuario.query.get(usuario_id)
            filter_info.append(f"Usuario: {usuario.nombre_completo if usuario else usuario_id}")
        if accion:
            filter_info.append(f"Acción: {accion}")
        if entidad:
            filter_info.append(f"Entidad: {entidad}")
        if fecha_inicio:
            filter_info.append(f"Desde: {fecha_inicio}")
        if fecha_fin:
            filter_info.append(f"Hasta: {fecha_fin}")
        
        elements.append(Paragraph(", ".join(filter_info), styles['Normal']))
    
    elements.append(Spacer(1, 20))
    
    # Datos del consultorio
    elements.append(Paragraph(f"<b>Consultorio:</b> {Config.CLINICA_NOMBRE}", styles['Normal']))
    elements.append(Paragraph(f"<b>Dirección:</b> {Config.CLINICA_DIRECCION}", styles['Normal']))
    elements.append(Spacer(1, 15))
    
    # Tabla de registros
    if registros:
        data = [['Fecha/Hora', 'Usuario', 'Acción', 'Entidad', 'ID Registro', 'Descripción']]
        
        for registro in registros:
            data.append([
                registro.fecha_hora.strftime('%d/%m/%Y\n%H:%M:%S'),
                registro.usuario.nombre_completo if registro.usuario else 'N/A',
                registro.accion,
                registro.entidad,
                str(registro.registro_id) if registro.registro_id else '-',
                registro.descripcion[:40] + ('...' if len(registro.descripcion) > 40 else '')
            ])
        
        table = Table(data, colWidths=[70, 80, 50, 50, 50, 150])
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#366092')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 8),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 8),
            ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#D9E1F2')),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
            ('FONTSIZE', (0, 1), (-1, -1), 7),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ]))
        
        elements.append(table)
    else:
        elements.append(Paragraph("<b>No se encontraron registros de auditoría con los filtros seleccionados</b>", styles['Normal']))
    
    elements.append(Spacer(1, 10))
    elements.append(Paragraph(f"<b>Total de registros:</b> {len(registros)}", styles['Normal']))
    
    # Firma
    elements.append(Spacer(1, 30))
    elements.append(Paragraph("_" * 50, styles['Normal']))
    elements.append(Paragraph("Responsable del Sistema", styles['Normal']))
    
    # Construir PDF
    doc.build(elements)
    buffer.seek(0)
    
    return send_file(
        buffer,
        mimetype='application/pdf',
        as_attachment=True,
        download_name=f'auditoria_{datetime.now().strftime("%Y%m%d_%H%M%S")}.pdf'
    )

@app.route('/api/auditoria')
@login_required
@permiso_requerido('gerencial')
def api_auditoria():
    usuario_id = request.args.get('usuario')
    accion = request.args.get('accion')
    entidad = request.args.get('entidad')
    fecha_inicio = request.args.get('fecha_inicio')
    fecha_fin = request.args.get('fecha_fin')
    pagina = request.args.get('pagina', 1, type=int)
    por_pagina = request.args.get('por_pagina', 20, type=int)
    
    query = Auditoria.query.join(Usuario)
    
    if usuario_id:
        query = query.filter(Auditoria.usuario_id == usuario_id)
    if accion:
        query = query.filter(Auditoria.accion == accion)
    if entidad:
        query = query.filter(Auditoria.entidad == entidad)
    if fecha_inicio:
        try:
            fecha_inicio_dt = datetime.strptime(fecha_inicio, '%Y-%m-%d')
            query = query.filter(Auditoria.fecha_hora >= fecha_inicio_dt)
        except ValueError:
            pass
    if fecha_fin:
        try:
            fecha_fin_dt = datetime.strptime(fecha_fin + ' 23:59:59', '%Y-%m-%d %H:%M:%S')
            query = query.filter(Auditoria.fecha_hora <= fecha_fin_dt)
        except ValueError:
            pass
    
    registros = query.order_by(Auditoria.fecha_hora.desc()).paginate(
        page=pagina, per_page=por_pagina, error_out=False)
    
    return jsonify({
        'registros': [{
            'id': r.id,
            'fecha_hora': r.fecha_hora.strftime('%d/%m/%Y %H:%M:%S'),
            'usuario': r.usuario.nombre_completo if r.usuario else 'Usuario Eliminado',
            'usuario_id': r.usuario_id,
            'accion': r.accion,
            'entidad': r.entidad,
            'registro_id': r.registro_id,
            'descripcion': r.descripcion,
            'ip_address': r.ip_address
        } for r in registros.items],
        'total': registros.total,
        'paginas': registros.pages,
        'pagina': registros.page
    })

@app.route('/api/auditoria/<int:id>')
@login_required
@permiso_requerido('gerencial')
def detalle_auditoria(id):
    registro = Auditoria.query.get_or_404(id)
    
    return jsonify({
        'id': registro.id,
        'fecha_hora': registro.fecha_hora.strftime('%d/%m/%Y %H:%M:%S'),
        'usuario': registro.usuario.nombre_completo if registro.usuario else 'Usuario Eliminado',
        'usuario_id': registro.usuario_id,
        'accion': registro.accion,
        'entidad': registro.entidad,
        'registro_id': registro.registro_id,
        'descripcion': registro.descripcion,
        'datos_anteriores': registro.datos_anteriores,
        'datos_nuevos': registro.datos_nuevos,
        'ip_address': registro.ip_address,
        'user_agent': registro.user_agent
    })

@app.route('/api/auditoria/estadisticas')
@login_required
@permiso_requerido('gerencial')
def estadisticas_auditoria():
    hoy = date.today()
    inicio_hoy = datetime.combine(hoy, datetime.min.time())
    fin_hoy = datetime.combine(hoy, datetime.max.time())
    
    total_registros = Auditoria.query.count()
    registros_hoy = Auditoria.query.filter(
        Auditoria.fecha_hora >= inicio_hoy,
        Auditoria.fecha_hora <= fin_hoy
    ).count()
    
    usuarios_activos = Usuario.query.filter_by(activo=True).count()
    
    acciones_criticas = Auditoria.query.filter(
        Auditoria.accion.in_(['delete', 'login_failed'])
    ).count()
    
    return jsonify({
        'total_registros': total_registros,
        'registros_hoy': registros_hoy,
        'usuarios_activos': usuarios_activos,
        'acciones_criticas': acciones_criticas
    })

# ========== ERROR HANDLERS ==========

@app.errorhandler(404)
def page_not_found(e):
    if request.path.startswith('/api/'):
        return jsonify({'error': 'Recurso no encontrado'}), 404
    return render_template('errors/404.html'), 404

@app.errorhandler(403)
def forbidden(e):
    if request.path.startswith('/api/'):
        return jsonify({'error': 'No autorizado'}), 403
    return render_template('errors/403.html'), 403

@app.errorhandler(500)
def internal_server_error(e):
    app.logger.error(f'Error 500: {e}')
    if request.path.startswith('/api/'):
        return jsonify({'error': 'Error interno del servidor'}), 500
    return render_template('errors/500.html'), 500

# ========== INICIALIZACIÓN ==========

def crear_usuario_admin():
    with app.app_context():
        # Crear tablas si no existen
        db.create_all()
        
        # Crear usuario admin por defecto si no existe
        admin = Usuario.query.filter_by(username='admin').first()
        if not admin:
            admin = Usuario(
                username='admin',
                email='admin@consultorio.com',
                nombre_completo='Administrador del Sistema',
                rol='admin'
            )
            admin.set_password('admin123')
            db.session.add(admin)
            
            # Crear usuario operativo de ejemplo
            operativo = Usuario(
                username='operativo',
                email='operativo@consultorio.com',
                nombre_completo='Personal Operativo',
                rol='operativo'
            )
            operativo.set_password('operativo123')
            db.session.add(operativo)
            
            # Crear usuario gerencial de ejemplo
            gerencial = Usuario(
                username='gerencial',
                email='gerencial@consultorio.com',
                nombre_completo='Gerente General',
                rol='gerencial'
            )
            gerencial.set_password('gerencial123')
            db.session.add(gerencial)
            
            db.session.commit()
            print("Usuarios creados:")
            print("Admin: admin / admin123")
            print("Operativo: operativo / operativo123")
            print("Gerencial: gerencial / gerencial123")







# ========== REPORTES PDF ADICIONALES ==========

@app.route('/api/reportes/pacientes-pdf')
@login_required
@permiso_requerido('gerencial')
def reporte_pacientes_pdf():
    # Obtener todos los pacientes activos
    pacientes = Paciente.query.filter_by(activo=True).order_by(Paciente.apellido_paterno).all()
    
    # Crear PDF
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter)
    elements = []
    
    styles = getSampleStyleSheet()
    
    # Título
    title_style = ParagraphStyle(
        'PacientesTitle',
        parent=styles['Title'],
        fontSize=16,
        alignment=TA_CENTER,
        spaceAfter=20
    )
    
    elements.append(Paragraph(f"REPORTE DE PACIENTES - {Config.CLINICA_NOMBRE}", title_style))
    elements.append(Paragraph(f"Generado el: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}", styles['Normal']))
    elements.append(Spacer(1, 20))
    
    # Datos del consultorio
    elements.append(Paragraph(f"<b>Consultorio:</b> {Config.CLINICA_NOMBRE}", styles['Normal']))
    elements.append(Paragraph(f"<b>Dirección:</b> {Config.CLINICA_DIRECCION}", styles['Normal']))
    elements.append(Paragraph(f"<b>Teléfono:</b> {Config.CLINICA_TELEFONO}", styles['Normal']))
    elements.append(Spacer(1, 20))
    
    # Estadísticas
    elements.append(Paragraph("ESTADÍSTICAS", styles['Heading2']))
    elements.append(Paragraph(f"<b>Total de pacientes activos:</b> {len(pacientes)}", styles['Normal']))
    
    # Contar por género
    masculinos = sum(1 for p in pacientes if p.genero == 'M')
    femeninos = sum(1 for p in pacientes if p.genero == 'F')
    otros = sum(1 for p in pacientes if p.genero == 'O')
    
    elements.append(Paragraph(f"<b>Distribución por género:</b> Masculino: {masculinos}, Femenino: {femeninos}, Otro: {otros}", styles['Normal']))
    
    # Calcular edad promedio
    if pacientes:
        edad_promedio = sum(calcular_edad(p.fecha_nacimiento) for p in pacientes) / len(pacientes)
        elements.append(Paragraph(f"<b>Edad promedio:</b> {edad_promedio:.1f} años", styles['Normal']))
    
    elements.append(Spacer(1, 20))
    
    # Tabla de pacientes
    elements.append(Paragraph("LISTA DE PACIENTES", styles['Heading2']))
    
    if pacientes:
        data = [['CI', 'Nombre Completo', 'Edad', 'Teléfono', 'Fecha Registro']]
        
        for paciente in pacientes:
            data.append([
                f"{paciente.ci} {paciente.expedido}",
                f"{paciente.nombre} {paciente.apellido_paterno} {paciente.apellido_materno or ''}",
                str(calcular_edad(paciente.fecha_nacimiento)),
                paciente.celular or paciente.telefono or 'N/A',
                paciente.fecha_registro.strftime('%d/%m/%Y')
            ])
        
        table = Table(data, colWidths=[80, 180, 40, 100, 80])
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4F81BD')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 10),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#DCE6F1')),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
            ('FONTSIZE', (0, 1), (-1, -1), 8),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ]))
        
        elements.append(table)
    else:
        elements.append(Paragraph("No hay pacientes registrados", styles['Normal']))
    
    elements.append(Spacer(1, 20))
    
    # Firma
    elements.append(Spacer(1, 30))
    elements.append(Paragraph("_" * 50, styles['Normal']))
    elements.append(Paragraph("Responsable del Sistema", styles['Normal']))
    
    # Construir PDF
    doc.build(elements)
    buffer.seek(0)
    
    hoy = date.today().strftime('%Y%m%d')
    return send_file(
        buffer,
        mimetype='application/pdf',
        as_attachment=True,
        download_name=f'reporte_pacientes_{hoy}.pdf'
    )

@app.route('/api/reportes/citas-pdf')
@login_required
@permiso_requerido('gerencial')
def reporte_citas_pdf():
    fecha_inicio = request.args.get('fecha_inicio', date.today().isoformat())
    fecha_fin = request.args.get('fecha_fin', date.today().isoformat())
    
    try:
        fecha_inicio_dt = datetime.strptime(fecha_inicio, '%Y-%m-%d').date()
        fecha_fin_dt = datetime.strptime(fecha_fin, '%Y-%m-%d').date()
    except ValueError:
        return jsonify({'error': 'Formato de fecha inválido'}), 400
    
    # Obtener citas en el período
    citas = Cita.query.filter(
        Cita.fecha >= fecha_inicio_dt,
        Cita.fecha <= fecha_fin_dt
    ).order_by(Cita.fecha, Cita.hora).all()
    
    # Crear PDF
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter)
    elements = []
    
    styles = getSampleStyleSheet()
    
    # Título
    title_style = ParagraphStyle(
        'CitasTitle',
        parent=styles['Title'],
        fontSize=16,
        alignment=TA_CENTER,
        spaceAfter=20
    )
    
    elements.append(Paragraph(f"REPORTE DE CITAS - {Config.CLINICA_NOMBRE}", title_style))
    elements.append(Paragraph(f"Período: {fecha_inicio} a {fecha_fin}", styles['Normal']))
    elements.append(Spacer(1, 20))
    
    # Datos del consultorio
    elements.append(Paragraph(f"<b>Consultorio:</b> {Config.CLINICA_NOMBRE}", styles['Normal']))
    elements.append(Paragraph(f"<b>Dirección:</b> {Config.CLINICA_DIRECCION}", styles['Normal']))
    elements.append(Spacer(1, 20))
    
    # Estadísticas
    elements.append(Paragraph("ESTADÍSTICAS DEL PERÍODO", styles['Heading2']))
    
    if citas:
        # Contar por estado
        estados = {}
        for cita in citas:
            estados[cita.estado] = estados.get(cita.estado, 0) + 1
        
        elements.append(Paragraph(f"<b>Total de citas:</b> {len(citas)}", styles['Normal']))
        
        for estado, cantidad in estados.items():
            elements.append(Paragraph(f"<b>{estado.title()}:</b> {cantidad}", styles['Normal']))
        
        # Ingresos por citas
        ingresos_citas = sum(c.monto for c in citas)
        elements.append(Paragraph(f"<b>Ingresos por citas:</b> Bs {ingresos_citas:,.2f}", styles['Normal']))
    else:
        elements.append(Paragraph("No hay citas en este período", styles['Normal']))
    
    elements.append(Spacer(1, 20))
    
    # Tabla de citas
    if citas:
        elements.append(Paragraph("DETALLE DE CITAS", styles['Heading2']))
        
        data = [['Fecha', 'Hora', 'Paciente', 'Tipo', 'Estado', 'Monto (Bs)']]
        
        for cita in citas:
            data.append([
                cita.fecha.strftime('%d/%m/%Y'),
                cita.hora.strftime('%H:%M'),
                f"{cita.paciente.nombre} {cita.paciente.apellido_paterno}",
                cita.tipo_cita,
                cita.estado.title(),
                f"{cita.monto:,.2f}" if cita.monto else "0.00"
            ])
        
        table = Table(data, colWidths=[70, 50, 120, 80, 80, 60])
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#366092')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 9),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 10),
            ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#D9E1F2')),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
            ('FONTSIZE', (0, 1), (-1, -1), 8),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ]))
        
        elements.append(table)
    
    elements.append(Spacer(1, 20))
    
    # Firma
    elements.append(Spacer(1, 30))
    elements.append(Paragraph("_" * 50, styles['Normal']))
    elements.append(Paragraph("Responsable del Sistema", styles['Normal']))
    
    # Construir PDF
    doc.build(elements)
    buffer.seek(0)
    
    return send_file(
        buffer,
        mimetype='application/pdf',
        as_attachment=True,
        download_name=f'reporte_citas_{fecha_inicio}_{fecha_fin}.pdf'
    )

@app.route('/api/reportes/tratamientos-pdf')
@login_required
@permiso_requerido('gerencial')
def reporte_tratamientos_pdf():
    # Obtener tratamientos y estadísticas
    tratamientos = Tratamiento.query.filter_by(activo=True).all()
    
    # Obtener tratamientos más solicitados
    tratamientos_populares = db.session.query(
        Tratamiento.nombre,
        db.func.count(TratamientoPaciente.id).label('cantidad'),
        db.func.sum(TratamientoPaciente.monto).label('ingresos')
    ).join(TratamientoPaciente).group_by(Tratamiento.id).order_by(db.func.count(TratamientoPaciente.id).desc()).limit(10).all()
    
    # Crear PDF
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter)
    elements = []
    
    styles = getSampleStyleSheet()
    
    # Título
    title_style = ParagraphStyle(
        'TratamientosTitle',
        parent=styles['Title'],
        fontSize=16,
        alignment=TA_CENTER,
        spaceAfter=20
    )
    
    elements.append(Paragraph(f"REPORTE DE TRATAMIENTOS - {Config.CLINICA_NOMBRE}", title_style))
    elements.append(Paragraph(f"Generado el: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}", styles['Normal']))
    elements.append(Spacer(1, 20))
    
    # Datos del consultorio
    elements.append(Paragraph(f"<b>Consultorio:</b> {Config.CLINICA_NOMBRE}", styles['Normal']))
    elements.append(Paragraph(f"<b>Dirección:</b> {Config.CLINICA_DIRECCION}", styles['Normal']))
    elements.append(Spacer(1, 20))
    
    # Estadísticas
    elements.append(Paragraph("ESTADÍSTICAS", styles['Heading2']))
    elements.append(Paragraph(f"<b>Total de tratamientos activos:</b> {len(tratamientos)}", styles['Normal']))
    
    # Distribución por categoría
    categorias = {}
    for tratamiento in tratamientos:
        categorias[tratamiento.categoria] = categorias.get(tratamiento.categoria, 0) + 1
    
    for categoria, cantidad in categorias.items():
        elements.append(Paragraph(f"<b>{categoria}:</b> {cantidad}", styles['Normal']))
    
    elements.append(Spacer(1, 20))
    
    # Tratamientos más populares
    elements.append(Paragraph("TRATAMIENTOS MÁS SOLICITADOS", styles['Heading2']))
    
    if tratamientos_populares:
        data = [['#', 'Tratamiento', 'Cantidad', 'Ingresos (Bs)']]
        
        for i, (nombre, cantidad, ingresos) in enumerate(tratamientos_populares, 1):
            data.append([
                str(i),
                nombre[:30] + ('...' if len(nombre) > 30 else ''),
                str(cantidad),
                f"{ingresos or 0:,.2f}"
            ])
        
        table = Table(data, colWidths=[30, 200, 70, 80])
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#9BBB59')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 9),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 10),
            ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#EBF1DE')),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
            ('FONTSIZE', (0, 1), (-1, -1), 8),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ]))
        
        elements.append(table)
    
    elements.append(Spacer(1, 20))
    
    # Lista completa de tratamientos
    elements.append(Paragraph("CATÁLOGO DE TRATAMIENTOS", styles['Heading2']))
    
    if tratamientos:
        data = [['Código', 'Nombre', 'Categoría', 'Precio (Bs)']]
        
        for tratamiento in tratamientos:
            data.append([
                tratamiento.codigo,
                tratamiento.nombre[:25] + ('...' if len(tratamiento.nombre) > 25 else ''),
                tratamiento.categoria,
                f"{tratamiento.precio:,.2f}"
            ])
        
        table = Table(data, colWidths=[60, 150, 100, 70])
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4F81BD')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 9),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 10),
            ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#DCE6F1')),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
            ('FONTSIZE', (0, 1), (-1, -1), 8),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ]))
        
        elements.append(table)
    
    elements.append(Spacer(1, 20))
    
    # Firma
    elements.append(Spacer(1, 30))
    elements.append(Paragraph("_" * 50, styles['Normal']))
    elements.append(Paragraph("Responsable del Sistema", styles['Normal']))
    
    # Construir PDF
    doc.build(elements)
    buffer.seek(0)
    
    hoy = date.today().strftime('%Y%m%d')
    return send_file(
        buffer,
        mimetype='application/pdf',
        as_attachment=True,
        download_name=f'reporte_tratamientos_{hoy}.pdf'
    )

# ========== API ESTADÍSTICAS PACIENTES ==========

@app.route('/api/estadisticas/pacientes')
@login_required
@permiso_requerido('gerencial')
def estadisticas_pacientes_api():
    total_pacientes = Paciente.query.count()
    pacientes_activos = Paciente.query.filter_by(activo=True).count()
    
    # Calcular frecuencia promedio de visitas
    total_citas = Cita.query.count()
    frecuencia = total_citas / pacientes_activos if pacientes_activos > 0 else 0
    
    # Calcular tasa de retención (pacientes con cita en los últimos 3 meses)
    tres_meses_atras = date.today() - timedelta(days=90)
    pacientes_con_citas_recientes = Paciente.query.filter(
        Paciente.citas.any(Cita.fecha >= tres_meses_atras)
    ).count()
    
    retention_rate = (pacientes_con_citas_recientes / pacientes_activos * 100) if pacientes_activos > 0 else 0
    
    return jsonify({
        'total': total_pacientes,
        'activos': pacientes_activos,
        'frecuencia': round(frecuencia, 1),
        'retention': round(retention_rate, 1)
    })











if __name__ == '__main__':
    crear_usuario_admin()
    app.run(debug=True, host='0.0.0.0', port=5000)