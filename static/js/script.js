const socket = io();

const startBtn = document.getElementById('startBtn');
const stopBtn = document.getElementById('stopBtn');
const statusBox = document.getElementById('status');
const statusMessage = document.getElementById('statusMessage');
const resultDiv = document.getElementById('result');

// Iconos para diferentes estados
const statusIcons = {
    info: 'ℹ️',
    success: '✅',
    error: '❌',
    warning: '⚠️',
    processing: '🔍'
};

// Iniciar escáner
startBtn.addEventListener('click', () => {
    socket.emit('start_scanner');
    startBtn.disabled = true;
    stopBtn.disabled = false;
});

// Detener escáner
stopBtn.addEventListener('click', () => {
    socket.emit('stop_scanner');
    startBtn.disabled = false;
    stopBtn.disabled = true;
});

// Recibir estado del escáner
socket.on('scanner_status', (data) => {
    const icon = statusIcons[data.status] || '📡';
    document.querySelector('.status-icon').textContent = icon;
    statusMessage.textContent = data.message;
    
    statusBox.className = `status-box status-${data.status}`;
});

// Recibir datos del código de barras
socket.on('barcode_data', (data) => {
    console.log('Datos recibidos:', data);
    displayResult(data);
    
    // Efecto de parpadeo para indicar nueva lectura
    resultDiv.classList.add('pulse');
    setTimeout(() => resultDiv.classList.remove('pulse'), 1000);
});

function displayResult(data) {
    const fullName = `${data.first_name} ${data.middle_name || ''}`.trim();
    const fullLastName = `${data.last_name} ${data.second_last_name}`.trim();
    
    document.getElementById('docNumber').textContent = data.document_info.document_number;
    document.getElementById('names').textContent = fullName;
    document.getElementById('lastNames').textContent = fullLastName;
    document.getElementById('birthDate').textContent = data.birth_date;
    document.getElementById('gender').textContent = data.gender === 'M' ? '👨 Masculino' : '👩 Femenino';
    document.getElementById('bloodType').textContent = data.blood_type;
    document.getElementById('department').textContent = data.location.department;
    document.getElementById('municipality').textContent = data.location.municipality;
    
    resultDiv.style.display = 'block';
}

// Manejo de conexión/desconexión
socket.on('connect', () => {
    console.log('Conectado al servidor');
});

socket.on('disconnect', () => {
    console.log('Desconectado del servidor');
    statusMessage.textContent = '❌ Desconectado del servidor';
    startBtn.disabled = false;
    stopBtn.disabled = true;
});