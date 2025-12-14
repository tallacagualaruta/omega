// Funciones utilitarias para el sistema

// Formatear fecha en formato boliviano
function formatDate(date, includeTime = false) {
    if (!date) return '';
    
    const d = new Date(date);
    const day = String(d.getDate()).padStart(2, '0');
    const month = String(d.getMonth() + 1).padStart(2, '0');
    const year = d.getFullYear();
    
    if (includeTime) {
        const hours = String(d.getHours()).padStart(2, '0');
        const minutes = String(d.getMinutes()).padStart(2, '0');
        return `${day}/${month}/${year} ${hours}:${minutes}`;
    }
    
    return `${day}/${month}/${year}`;
}

// Calcular edad a partir de fecha de nacimiento
function calculateAge(birthDate) {
    const today = new Date();
    const birth = new Date(birthDate);
    let age = today.getFullYear() - birth.getFullYear();
    const monthDiff = today.getMonth() - birth.getMonth();
    
    if (monthDiff < 0 || (monthDiff === 0 && today.getDate() < birth.getDate())) {
        age--;
    }
    
    return age;
}

// Validar email
function isValidEmail(email) {
    const re = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    return re.test(email);
}

// Validar teléfono boliviano (formato simple)
function isValidPhone(phone) {
    const re = /^[0-9+-\s()]{7,15}$/;
    return re.test(phone);
}

// Generar código único para tratamientos
function generateTreatmentCode(categoria) {
    const prefix = categoria.substring(0, 3).toUpperCase();
    const timestamp = Date.now().toString().slice(-6);
    return `${prefix}${timestamp}`;
}

// Filtrar arrays de objetos por propiedad
function filterByProperty(array, property, value) {
    return array.filter(item => 
        item[property]?.toString().toLowerCase().includes(value.toLowerCase())
    );
}

// Ordenar arrays de objetos por propiedad
function sortByProperty(array, property, ascending = true) {
    return array.sort((a, b) => {
        const valA = a[property];
        const valB = b[property];
        
        if (valA < valB) return ascending ? -1 : 1;
        if (valA > valB) return ascending ? 1 : -1;
        return 0;
    });
}

// Exportar datos a CSV
function exportToCSV(data, filename) {
    if (!data || data.length === 0) {
        console.error('No hay datos para exportar');
        return;
    }
    
    const headers = Object.keys(data[0]);
    const csvRows = [
        headers.join(','),
        ...data.map(row => 
            headers.map(header => {
                const value = row[header];
                // Escapar comillas y comas
                const escaped = ('' + value).replace(/"/g, '""');
                return `"${escaped}"`;
            }).join(',')
        )
    ];
    
    const csvString = csvRows.join('\n');
    const blob = new Blob([csvString], { type: 'text/csv;charset=utf-8;' });
    const link = document.createElement('a');
    
    if (navigator.msSaveBlob) {
        // Para IE
        navigator.msSaveBlob(blob, filename);
    } else {
        // Para navegadores modernos
        link.href = URL.createObjectURL(blob);
        link.download = filename;
        link.style.display = 'none';
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
    }
}

// Copiar texto al portapapeles
function copyToClipboard(text) {
    return new Promise((resolve, reject) => {
        if (navigator.clipboard && window.isSecureContext) {
            navigator.clipboard.writeText(text).then(resolve).catch(reject);
        } else {
            // Fallback para navegadores antiguos
            const textArea = document.createElement('textarea');
            textArea.value = text;
            textArea.style.position = 'fixed';
            textArea.style.left = '-999999px';
            textArea.style.top = '-999999px';
            document.body.appendChild(textArea);
            textArea.focus();
            textArea.select();
            
            try {
                document.execCommand('copy');
                resolve();
            } catch (err) {
                reject(err);
            }
            
            textArea.remove();
        }
    });
}

// Formatear nombre completo
function formatFullName(nombre, apellidoPaterno, apellidoMaterno = '') {
    let fullName = nombre + ' ' + apellidoPaterno;
    if (apellidoMaterno) {
        fullName += ' ' + apellidoMaterno;
    }
    return fullName.trim();
}

// Calcular pagos pendientes
function calculatePendingPayment(total, paid) {
    return Math.max(0, total - paid);
}

// Generar un ID único simple
function generateSimpleId() {
    return Date.now().toString(36) + Math.random().toString(36).substr(2);
}

// Limpiar y formatear CI boliviano
function formatCI(ci, expedido = '') {
    let formattedCI = ci.replace(/\D/g, '');
    if (expedido) {
        formattedCI += ' ' + expedido.toUpperCase();
    }
    return formattedCI;
}

// Exportar funciones para uso global
window.formatDate = formatDate;
window.calculateAge = calculateAge;
window.isValidEmail = isValidEmail;
window.isValidPhone = isValidPhone;
window.generateTreatmentCode = generateTreatmentCode;
window.filterByProperty = filterByProperty;
window.sortByProperty = sortByProperty;
window.exportToCSV = exportToCSV;
window.copyToClipboard = copyToClipboard;
window.formatFullName = formatFullName;
window.calculatePendingPayment = calculatePendingPayment;
window.generateSimpleId = generateSimpleId;
window.formatCI = formatCI;