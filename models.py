from datetime import datetime
from database import db
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
import json

class Usuario(db.Model, UserMixin):
    __tablename__ = 'usuarios'
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    nombre_completo = db.Column(db.String(100), nullable=False)
    rol = db.Column(db.String(20), nullable=False, default='operativo')
    especialidad = db.Column(db.String(100))
    telefono = db.Column(db.String(20))
    direccion = db.Column(db.String(200))
    fecha_registro = db.Column(db.DateTime, default=datetime.utcnow)
    ultimo_acceso = db.Column(db.DateTime)
    activo = db.Column(db.Boolean, default=True)
    
    # Relaciones
    citas = db.relationship('Cita', backref='asignado_a', lazy=True)
    pagos = db.relationship('Pago', backref='usuario', lazy=True)
    gastos = db.relationship('Gasto', backref='usuario', lazy=True)
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
    
    def tiene_permiso(self, permiso):
        from app import app
        roles_permisos = app.config['ROLES']
        if self.rol in roles_permisos:
            return permiso in roles_permisos[self.rol]
        return False
    
    def to_dict(self):
        return {
            'id': self.id,
            'username': self.username,
            'email': self.email,
            'nombre_completo': self.nombre_completo,
            'rol': self.rol,
            'especialidad': self.especialidad,
            'telefono': self.telefono,
            'fecha_registro': self.fecha_registro.strftime('%Y-%m-%d'),
            'activo': self.activo
        }

class Paciente(db.Model):
    __tablename__ = 'pacientes'
    
    id = db.Column(db.Integer, primary_key=True)
    ci = db.Column(db.String(15), unique=True, nullable=False)
    expedido = db.Column(db.String(2), default='LP')
    nombre = db.Column(db.String(50), nullable=False)
    apellido_paterno = db.Column(db.String(50), nullable=False)
    apellido_materno = db.Column(db.String(50))
    fecha_nacimiento = db.Column(db.Date, nullable=False)
    genero = db.Column(db.String(1), nullable=False)  # M, F, O
    telefono = db.Column(db.String(20))
    celular = db.Column(db.String(20), nullable=False)
    email = db.Column(db.String(120))
    direccion = db.Column(db.String(200))
    ciudad = db.Column(db.String(50), default='La Paz')
    ocupacion = db.Column(db.String(100))
    referencia = db.Column(db.String(200))
    contacto_emergencia_nombre = db.Column(db.String(100))
    contacto_emergencia_telefono = db.Column(db.String(20))
    contacto_emergencia_parentesco = db.Column(db.String(50))
    alergias = db.Column(db.Text)
    enfermedades_cronicas = db.Column(db.Text)
    medicamentos_actuales = db.Column(db.Text)
    seguro_medico = db.Column(db.String(100))
    numero_seguro = db.Column(db.String(50))
    fecha_registro = db.Column(db.DateTime, default=datetime.utcnow)
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'))
    activo = db.Column(db.Boolean, default=True)
    
    # Relaciones
    citas = db.relationship('Cita', backref='paciente', lazy=True)
    tratamientos = db.relationship('TratamientoPaciente', backref='paciente', lazy=True)
    pagos = db.relationship('Pago', backref='paciente', lazy=True)
    
    def get_nombre_completo(self):
        return f"{self.nombre} {self.apellido_paterno} {self.apellido_materno or ''}"
    
    def calcular_edad(self):
        today = datetime.today()
        age = today.year - self.fecha_nacimiento.year
        if (today.month, today.day) < (self.fecha_nacimiento.month, self.fecha_nacimiento.day):
            age -= 1
        return age

class Cita(db.Model):
    __tablename__ = 'citas'
    
    id = db.Column(db.Integer, primary_key=True)
    paciente_id = db.Column(db.Integer, db.ForeignKey('pacientes.id'), nullable=False)
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=False)
    fecha = db.Column(db.Date, nullable=False)
    hora = db.Column(db.Time, nullable=False)
    duracion = db.Column(db.Integer, default=30)  # en minutos
    tipo_cita = db.Column(db.String(50), nullable=False)
    estado = db.Column(db.String(20), default='programada')
    motivo = db.Column(db.Text, nullable=False)
    diagnostico = db.Column(db.Text)
    tratamiento_recomendado = db.Column(db.Text)
    observaciones = db.Column(db.Text)
    monto = db.Column(db.Float, default=0.0)
    fecha_creacion = db.Column(db.DateTime, default=datetime.utcnow)
    fecha_actualizacion = db.Column(db.DateTime, onupdate=datetime.utcnow)
    
    def to_dict(self):
        return {
            'id': self.id,
            'paciente_id': self.paciente_id,
            'paciente_nombre': self.paciente.get_nombre_completo(),
            'fecha': self.fecha.strftime('%Y-%m-%d'),
            'hora': self.hora.strftime('%H:%M'),
            'duracion': self.duracion,
            'tipo_cita': self.tipo_cita,
            'estado': self.estado,
            'motivo': self.motivo[:100],
            'monto': self.monto
        }

class Tratamiento(db.Model):
    __tablename__ = 'tratamientos'
    
    id = db.Column(db.Integer, primary_key=True)
    codigo = db.Column(db.String(20), unique=True, nullable=False)
    nombre = db.Column(db.String(100), nullable=False)
    descripcion = db.Column(db.Text)
    categoria = db.Column(db.String(50), nullable=False)
    precio = db.Column(db.Float, nullable=False)
    duracion_estimada = db.Column(db.Integer)  # en minutos
    material_requerido = db.Column(db.Text)
    instrucciones = db.Column(db.Text)
    activo = db.Column(db.Boolean, default=True)
    fecha_creacion = db.Column(db.DateTime, default=datetime.utcnow)
    
    pacientes = db.relationship('TratamientoPaciente', backref='tratamiento', lazy=True)

class TratamientoPaciente(db.Model):
    __tablename__ = 'tratamientos_pacientes'
    
    id = db.Column(db.Integer, primary_key=True)
    paciente_id = db.Column(db.Integer, db.ForeignKey('pacientes.id'), nullable=False)
    tratamiento_id = db.Column(db.Integer, db.ForeignKey('tratamientos.id'), nullable=False)
    fecha_inicio = db.Column(db.Date, nullable=False)
    fecha_fin = db.Column(db.Date)
    diente = db.Column(db.String(10))
    cara_dental = db.Column(db.String(20))
    observaciones = db.Column(db.Text)
    monto = db.Column(db.Float, nullable=False)
    monto_pagado = db.Column(db.Float, default=0.0)
    estado = db.Column(db.String(20), default='pendiente')  # pendiente, en_proceso, completado
    fecha_creacion = db.Column(db.DateTime, default=datetime.utcnow)

class Pago(db.Model):
    __tablename__ = 'pagos'
    
    id = db.Column(db.Integer, primary_key=True)
    paciente_id = db.Column(db.Integer, db.ForeignKey('pacientes.id'), nullable=False)
    tratamiento_id = db.Column(db.Integer, db.ForeignKey('tratamientos_pacientes.id'), nullable=False)
    fecha = db.Column(db.Date, nullable=False)
    monto = db.Column(db.Float, nullable=False)
    metodo_pago = db.Column(db.String(20), nullable=False)
    numero_comprobante = db.Column(db.String(50))
    banco = db.Column(db.String(50))
    observaciones = db.Column(db.Text)
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'))
    fecha_registro = db.Column(db.DateTime, default=datetime.utcnow)

class Gasto(db.Model):
    __tablename__ = 'gastos'
    
    id = db.Column(db.Integer, primary_key=True)
    fecha = db.Column(db.Date, nullable=False)
    categoria = db.Column(db.String(50), nullable=False)
    descripcion = db.Column(db.String(200), nullable=False)
    proveedor = db.Column(db.String(100))
    numero_factura = db.Column(db.String(50))
    monto = db.Column(db.Float, nullable=False)
    metodo_pago = db.Column(db.String(20))
    observaciones = db.Column(db.Text)
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'))
    fecha_registro = db.Column(db.DateTime, default=datetime.utcnow)

class Auditoria(db.Model):
    __tablename__ = 'auditoria'
    
    id = db.Column(db.Integer, primary_key=True)
    fecha_hora = db.Column(db.DateTime, default=datetime.utcnow)
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'))
    accion = db.Column(db.String(50), nullable=False)  # create, update, delete, view, login, logout
    entidad = db.Column(db.String(50), nullable=False)  # paciente, cita, tratamiento, pago, gasto, usuario
    registro_id = db.Column(db.Integer)
    descripcion = db.Column(db.Text)
    datos_anteriores = db.Column(db.Text)  # JSON con datos anteriores
    datos_nuevos = db.Column(db.Text)  # JSON con datos nuevos
    ip_address = db.Column(db.String(45))
    user_agent = db.Column(db.Text)
    
    usuario = db.relationship('Usuario', backref='actividades_auditoria')