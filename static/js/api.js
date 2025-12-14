// Funciones para interactuar con la API del sistema

const API_BASE = '';

// Configuración por defecto para fetch
const defaultHeaders = {
    'Content-Type': 'application/json',
    'Accept': 'application/json'
};

// Manejo de errores de API
async function handleResponse(response) {
    if (!response.ok) {
        const error = await response.json().catch(() => ({
            error: `Error ${response.status}: ${response.statusText}`
        }));
        throw new Error(error.error || `Error ${response.status}`);
    }
    return response.json();
}

// Funciones CRUD genéricas
class ApiClient {
    // GET
    static async get(endpoint, params = {}) {
        const queryString = new URLSearchParams(params).toString();
        const url = `${API_BASE}${endpoint}${queryString ? `?${queryString}` : ''}`;
        
        try {
            const response = await fetch(url, {
                headers: defaultHeaders
            });
            return handleResponse(response);
        } catch (error) {
            console.error('GET Error:', error);
            throw error;
        }
    }
    
    // POST
    static async post(endpoint, data = {}) {
        try {
            const response = await fetch(`${API_BASE}${endpoint}`, {
                method: 'POST',
                headers: defaultHeaders,
                body: JSON.stringify(data)
            });
            return handleResponse(response);
        } catch (error) {
            console.error('POST Error:', error);
            throw error;
        }
    }
    
    // PUT
    static async put(endpoint, data = {}) {
        try {
            const response = await fetch(`${API_BASE}${endpoint}`, {
                method: 'PUT',
                headers: defaultHeaders,
                body: JSON.stringify(data)
            });
            return handleResponse(response);
        } catch (error) {
            console.error('PUT Error:', error);
            throw error;
        }
    }
    
    // DELETE
    static async delete(endpoint) {
        try {
            const response = await fetch(`${API_BASE}${endpoint}`, {
                method: 'DELETE',
                headers: defaultHeaders
            });
            return handleResponse(response);
        } catch (error) {
            console.error('DELETE Error:', error);
            throw error;
        }
    }
}

// Funciones específicas para cada entidad
const PacientesApi = {
    getAll: (params) => ApiClient.get('/api/pacientes', params),
    getById: (id) => ApiClient.get(`/api/pacientes/${id}`),
    create: (data) => ApiClient.post('/api/pacientes', data),
    update: (id, data) => ApiClient.put(`/api/pacientes/${id}`, data),
    delete: (id) => ApiClient.delete(`/api/pacientes/${id}`),
    activate: (id) => ApiClient.put(`/api/pacientes/${id}/activar`)
};

const CitasApi = {
    getAll: (params) => ApiClient.get('/api/citas', params),
    getById: (id) => ApiClient.get(`/api/citas/${id}`),
    create: (data) => ApiClient.post('/api/citas', data),
    update: (id, data) => ApiClient.put(`/api/citas/${id}`, data),
    delete: (id) => ApiClient.delete(`/api/citas/${id}`),
    getCalendar: () => ApiClient.get('/api/citas/calendar')
};

const TratamientosApi = {
    getAll: (params) => ApiClient.get('/api/tratamientos', params),
    getById: (id) => ApiClient.get(`/api/tratamientos/${id}`),
    create: (data) => ApiClient.post('/api/tratamientos', data),
    update: (id, data) => ApiClient.put(`/api/tratamientos/${id}`, data),
    activate: (id) => ApiClient.put(`/api/tratamientos/${id}/activar`),
    deactivate: (id) => ApiClient.put(`/api/tratamientos/${id}/desactivar`)
};

const FinanzasApi = {
    getPagos: (params) => ApiClient.get('/api/finanzas/pagos', params),
    createPago: (data) => ApiClient.post('/api/finanzas/pagos', data),
    createGasto: (data) => ApiClient.post('/api/finanzas/gastos', data)
};

const ReportesApi = {
    financieroPDF: (params) => {
        const queryString = new URLSearchParams(params).toString();
        window.open(`${API_BASE}/api/reportes/financiero-pdf?${queryString}`, '_blank');
    },
    pacientesPDF: () => {
        window.open(`${API_BASE}/api/reportes/pacientes-pdf`, '_blank');
    },
    citasPDF: (params) => {
        const queryString = new URLSearchParams(params).toString();
        window.open(`${API_BASE}/api/reportes/citas-pdf?${queryString}`, '_blank');
    }
};

const AuditoriaApi = {
    getAll: (params) => ApiClient.get('/api/auditoria', params),
    getById: (id) => ApiClient.get(`/api/auditoria/${id}`),
    getEstadisticas: () => ApiClient.get('/api/auditoria/estadisticas'),
    exportar: (params) => {
        const queryString = new URLSearchParams(params).toString();
        window.open(`${API_BASE}/api/auditoria/exportar?${queryString}`, '_blank');
    }
};

// Exportar funciones para uso global
window.PacientesApi = PacientesApi;
window.CitasApi = CitasApi;
window.TratamientosApi = TratamientosApi;
window.FinanzasApi = FinanzasApi;
window.ReportesApi = ReportesApi;
window.AuditoriaApi = AuditoriaApi;
window.ApiClient = ApiClient;