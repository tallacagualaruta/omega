// Configuración de gráficos para el dashboard gerencial

let chartInstances = {};

// Inicializar todos los gráficos en la página
function initCharts() {
    // Gráfico de ingresos mensuales
    const ingresosCtx = document.getElementById('chartIngresos');
    if (ingresosCtx) {
        initIngresosChart(ingresosCtx);
    }
    
    // Gráfico de tratamientos
    const tratamientosCtx = document.getElementById('chartTratamientos');
    if (tratamientosCtx) {
        initTratamientosChart(tratamientosCtx);
    }
    
    // Gráfico de distribución por categoría
    const categoriasCtx = document.getElementById('chartCategorias');
    if (categoriasCtx) {
        initCategoriasChart(categoriasCtx);
    }
    
    // Gráfico de ingresos por mes (estadísticas)
    const ingresosMesCtx = document.getElementById('chartIngresosMes');
    if (ingresosMesCtx) {
        initIngresosMesChart(ingresosMesCtx);
    }
}

// Gráfico de ingresos mensuales (línea)
function initIngresosChart(ctx) {
    // Datos de ejemplo - en producción se obtendrían de la API
    const data = {
        labels: ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic'],
        datasets: [{
            label: 'Ingresos (Bs)',
            data: [12000, 19000, 15000, 25000, 22000, 30000, 28000, 32000, 35000, 30000, 40000, 45000],
            borderColor: 'rgb(75, 192, 192)',
            backgroundColor: 'rgba(75, 192, 192, 0.2)',
            tension: 0.1,
            fill: true
        }]
    };
    
    chartInstances.ingresos = new Chart(ctx, {
        type: 'line',
        data: data,
        options: {
            responsive: true,
            plugins: {
                legend: {
                    position: 'top',
                },
                tooltip: {
                    callbacks: {
                        label: function(context) {
                            return `Bs ${context.parsed.y.toLocaleString('es-BO')}`;
                        }
                    }
                }
            },
            scales: {
                y: {
                    beginAtZero: true,
                    ticks: {
                        callback: function(value) {
                            return `Bs ${value.toLocaleString('es-BO')}`;
                        }
                    }
                }
            }
        }
    });
}

// Gráfico de tratamientos más comunes (barras)
function initTratamientosChart(ctx) {
    // Los datos reales vendrían de la API
    const tratamientos = window.tratamientosData || [
        { nombre: 'Limpieza Dental', cantidad: 45 },
        { nombre: 'Ortodoncia', cantidad: 32 },
        { nombre: 'Blanqueamiento', cantidad: 28 },
        { nombre: 'Implantes', cantidad: 18 },
        { nombre: 'Extracciones', cantidad: 15 }
    ];
    
    const data = {
        labels: tratamientos.map(t => t.nombre),
        datasets: [{
            label: 'Cantidad',
            data: tratamientos.map(t => t.cantidad),
            backgroundColor: [
                'rgba(255, 99, 132, 0.6)',
                'rgba(54, 162, 235, 0.6)',
                'rgba(255, 206, 86, 0.6)',
                'rgba(75, 192, 192, 0.6)',
                'rgba(153, 102, 255, 0.6)'
            ],
            borderColor: [
                'rgba(255, 99, 132, 1)',
                'rgba(54, 162, 235, 1)',
                'rgba(255, 206, 86, 1)',
                'rgba(75, 192, 192, 1)',
                'rgba(153, 102, 255, 1)'
            ],
            borderWidth: 1
        }]
    };
    
    chartInstances.tratamientos = new Chart(ctx, {
        type: 'bar',
        data: data,
        options: {
            responsive: true,
            plugins: {
                legend: {
                    display: false
                }
            },
            scales: {
                y: {
                    beginAtZero: true,
                    ticks: {
                        stepSize: 1
                    }
                }
            }
        }
    });
}

// Gráfico de distribución por categoría (dona)
function initCategoriasChart(ctx) {
    const data = {
        labels: ['Preventivo', 'Restaurativo', 'Estético', 'Ortodoncia', 'Cirugía', 'Otros'],
        datasets: [{
            data: [35, 25, 15, 10, 10, 5],
            backgroundColor: [
                'rgba(255, 99, 132, 0.6)',
                'rgba(54, 162, 235, 0.6)',
                'rgba(255, 206, 86, 0.6)',
                'rgba(75, 192, 192, 0.6)',
                'rgba(153, 102, 255, 0.6)',
                'rgba(255, 159, 64, 0.6)'
            ],
            borderColor: [
                'rgba(255, 99, 132, 1)',
                'rgba(54, 162, 235, 1)',
                'rgba(255, 206, 86, 1)',
                'rgba(75, 192, 192, 1)',
                'rgba(153, 102, 255, 1)',
                'rgba(255, 159, 64, 1)'
            ],
            borderWidth: 1
        }]
    };
    
    chartInstances.categorias = new Chart(ctx, {
        type: 'doughnut',
        data: data,
        options: {
            responsive: true,
            plugins: {
                legend: {
                    position: 'bottom'
                }
            }
        }
    });
}

// Gráfico de ingresos por mes (estadísticas)
function initIngresosMesChart(ctx) {
    // Obtener datos de la página
    const ingresosData = window.ingresosPorMes || [];
    
    const meses = ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic'];
    const datos = Array(12).fill(0);
    
    ingresosData.forEach(item => {
        if (item.mes >= 1 && item.mes <= 12) {
            datos[item.mes - 1] = item.total || 0;
        }
    });
    
    const data = {
        labels: meses,
        datasets: [{
            label: 'Ingresos (Bs)',
            data: datos,
            backgroundColor: 'rgba(54, 162, 235, 0.6)',
            borderColor: 'rgba(54, 162, 235, 1)',
            borderWidth: 1
        }]
    };
    
    chartInstances.ingresosMes = new Chart(ctx, {
        type: 'bar',
        data: data,
        options: {
            responsive: true,
            plugins: {
                legend: {
                    display: false
                },
                tooltip: {
                    callbacks: {
                        label: function(context) {
                            return `Bs ${context.parsed.y.toLocaleString('es-BO')}`;
                        }
                    }
                }
            },
            scales: {
                y: {
                    beginAtZero: true,
                    ticks: {
                        callback: function(value) {
                            return `Bs ${value.toLocaleString('es-BO')}`;
                        }
                    }
                }
            }
        }
    });
}

// Actualizar datos de gráficos dinámicamente
async function updateCharts() {
    try {
        // Aquí se pueden hacer llamadas a la API para actualizar datos
        console.log('Actualizando gráficos...');
        
        // Ejemplo: Actualizar gráfico de tratamientos
        if (chartInstances.tratamientos) {
            // const nuevosDatos = await obtenerDatosDeTratamientos();
            // chartInstances.tratamientos.data.datasets[0].data = nuevosDatos;
            // chartInstances.tratamientos.update();
        }
        
    } catch (error) {
        console.error('Error actualizando gráficos:', error);
    }
}

// Destruir todos los gráficos
function destroyCharts() {
    Object.values(chartInstances).forEach(chart => {
        if (chart) chart.destroy();
    });
    chartInstances = {};
}

// Inicializar cuando el DOM esté listo
if (typeof Chart !== 'undefined') {
    document.addEventListener('DOMContentLoaded', initCharts);
    
    // Reinicializar gráficos cuando se redimensiona la ventana
    let resizeTimeout;
    window.addEventListener('resize', () => {
        clearTimeout(resizeTimeout);
        resizeTimeout = setTimeout(() => {
            destroyCharts();
            initCharts();
        }, 250);
    });
}

// Exportar funciones para uso global
window.initCharts = initCharts;
window.updateCharts = updateCharts;
window.destroyCharts = destroyCharts;