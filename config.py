import os
from datetime import timedelta

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'clave-secreta-super-segura-2024'
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or 'sqlite:///consultorio_dental.db'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)
    
    # Configuración Bolivia
    MONEDA = 'Bs'
    CIUDAD_DEFAULT = 'La Paz'
    PAIS = 'Bolivia'
    
    # Roles y permisos
    ROLES = {
        'admin': ['operativo', 'gerencial', 'admin'],
        'gerencial': ['gerencial'],
        'operativo': ['operativo'],
        'asistente': ['operativo']
    }
    
    # Configuración de la clínica
    CLINICA_NOMBRE = 'Consultorio Dental Bolivia'
    CLINICA_DIRECCION = 'Av. Principal #123, La Paz'
    CLINICA_TELEFONO = '+591 2 1234567'
    CLINICA_EMAIL = 'contacto@consultoriobolivia.bo'
    
    # Configuración de tratamientos
    CATEGORIAS_TRATAMIENTOS = [
        'Preventivo',
        'Restaurativo',
        'Estético',
        'Ortodoncia',
        'Cirugía',
        'Endodoncia',
        'Periodoncia',
        'Prótesis'
    ]
    
    # Estados de citas
    ESTADOS_CITA = ['programada', 'confirmada', 'en_proceso', 'completada', 'cancelada', 'no_asistio']
    
    # Métodos de pago
    METODOS_PAGO = ['efectivo', 'tarjeta_credito', 'tarjeta_debito', 'transferencia', 'deposito', 'cheque']
    
    # Categorías de gastos
    CATEGORIAS_GASTOS = [
        'insumos',
        'equipos',
        'personal',
        'servicios',
        'alquiler',
        'mantenimiento',
        'marketing',
        'impuestos',
        'otros'
    ]