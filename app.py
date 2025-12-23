from flask import Flask, render_template
from flask_socketio import SocketIO, emit
from threading import Thread
import serial.tools.list_ports
import serial
import json

from src.barcode.colombian_pdf417_decoder import ColombianIdCardPdf417Decoder

app = Flask(__name__)
app.config['SECRET_KEY'] = 'tu_clave_secreta_aqui'
socketio = SocketIO(app, cors_allowed_origins="*")

# Configuración del puerto serial
DEFAULT_SERIAL_PORT = 'COM3'
BAUD = 9600
COLOMBIAN_CEDULA_PDF417_TRUNKED_LEN = 200

NULL_BYTE = bytes('\x00', 'ascii')
PUB_SDK_MARK = bytes('PubDSK_', 'ascii')
SERIAL_PORT_NAMES = ['/dev/cu.usbmodem', '/dev/ttyACM', 'COM']

# Variable global para controlar el scanner
scanner_running = False
serial_port = None


def find_serial_port() -> str:
    """Encuentra automáticamente el puerto serial del lector"""
    ports = serial.tools.list_ports.comports()
    latest_port_number = 0
    latest_port_number_name = ''
    
    for port in ports:
        for name in SERIAL_PORT_NAMES:
            if port.device.startswith('/dev/cu.usbmodem'):
                return port.device
            if not port.device.startswith(name):
                continue
            port_number_str: str = port.device[len(name):]
            port_number = int(port_number_str.lstrip('0'))
            if port_number >= latest_port_number:
                latest_port_number = port_number
                latest_port_number_name = port.device
    
    return latest_port_number_name


def barcode_reader_thread():
    """Thread que lee continuamente del lector de códigos de barras"""
    global scanner_running, serial_port
    
    serial_port_path = find_serial_port()
    
    if not serial_port_path:
        print('No se encontró ningún puerto serial')
        serial_port_path = DEFAULT_SERIAL_PORT
        socketio.emit('scanner_status', {
            'status': 'warning',
            'message': f'Puerto serial no detectado. Usando {DEFAULT_SERIAL_PORT}'
        })
    
    print(f"Conectando al puerto: {serial_port_path}")
    socketio.emit('scanner_status', {
        'status': 'info',
        'message': f'Conectando al puerto {serial_port_path}...'
    })
    
    try:
        serial_port = serial.Serial(serial_port_path, BAUD, timeout=1)
        serial_port.flushInput()
        
        socketio.emit('scanner_status', {              
            'status': 'success',
            'message': '✅ Lector conectado. Esperando escaneo...'
        })
        
        frame = bytearray()
        
        while scanner_running:
            try:
                # Leer datos del puerto serial
                c = serial_port.read(COLOMBIAN_CEDULA_PDF417_TRUNKED_LEN)
                
                if not c:
                    continue
                
                print(f"Datos recibidos: {c[:50]}...")  # Debug
                frame.extend(c)
                
                # Buscar la marca PubDSK_
                pub_sdk_mark_idx = frame.find(PUB_SDK_MARK)
                if pub_sdk_mark_idx == -1:
                    continue
                
                # Ajustar el frame según el sistema operativo
                if frame[pub_sdk_mark_idx - 10:pub_sdk_mark_idx].count(NULL_BYTE) > 4:
                    frame = frame[pub_sdk_mark_idx - 24:]
                else:
                    frame = frame[pub_sdk_mark_idx - 13:]
                
                if len(frame) < 200:
                    continue
                
                # Limpiar buffers
                serial_port.flush()
                serial_port.flushInput()
                serial_port.flushOutput()
                
                # Decodificar los datos
                socketio.emit('scanner_status', {
                    'status': 'processing',
                    'message': '🔍 Procesando código...'
                })
                
                decoder = ColombianIdCardPdf417Decoder(frame)
                data = decoder.decode()
                
                if data:
                    # Convertir a diccionario
                    result = {
                        'first_name': data.first_name,
                        'middle_name': data.middle_name,
                        'last_name': data.last_name,
                        'second_last_name': data.second_last_name,
                        'birth_date': data.birth_date,
                        'blood_type': data.blood_type,
                        'gender': data.gender,
                        'location': {
                            'department': data.location.department,
                            'department_code': data.location.department_code,
                            'municipality': data.location.municipality,
                            'municipality_code': data.location.municipality_code,
                        },
                        'document_info': {
                            'document_number': data.document_info.document_number,
                            'afis_code': data.document_info.afis_code,
                            'finger_card': data.document_info.finger_card,
                        }
                    }
                    
                    print("Datos decodificados:", json.dumps(result, indent=2))
                    
                    # Enviar datos al navegador
                    socketio.emit('barcode_data', result)
                    socketio.emit('scanner_status', {
                        'status': 'success',
                        'message': '✅ Lectura exitosa. Esperando siguiente escaneo...'
                    })
                else:
                    socketio.emit('scanner_status', {
                        'status': 'error',
                        'message': '❌ No se pudo decodificar el código'
                    })
                
                # Limpiar frame
                frame = bytearray()
                
            except Exception as e:
                print(f"Error en lectura: {e}")
                socketio.emit('scanner_status', {
                    'status': 'error',
                    'message': f'Error: {str(e)}'
                })
                frame = bytearray()
                
    except serial.SerialException as e:
        print(f"Error al abrir puerto serial: {e}")
        socketio.emit('scanner_status', {
            'status': 'error',
            'message': f'❌ Error al conectar: {str(e)}'
        })
    finally:
        if serial_port and serial_port.is_open:
            serial_port.close()


@app.route('/')
def index():
    return render_template('index.html')


@socketio.on('connect')
def handle_connect():
    print('Cliente conectado')
    emit('scanner_status', {
        'status': 'info',
        'message': 'Conectado al servidor'
    })


@socketio.on('start_scanner')
def handle_start_scanner():
    global scanner_running
    
    if scanner_running:
        emit('scanner_status', {
            'status': 'warning',
            'message': 'El escáner ya está en ejecución'
        })
        return
    
    scanner_running = True
    thread = Thread(target=barcode_reader_thread)
    thread.daemon = True
    thread.start()
    
    emit('scanner_status', {
        'status': 'info',
        'message': 'Iniciando escáner...'
    })


@socketio.on('stop_scanner')
def handle_stop_scanner():
    global scanner_running, serial_port
    
    scanner_running = False
    
    if serial_port and serial_port.is_open:
        serial_port.close()
    
    emit('scanner_status', {
        'status': 'info',
        'message': '⏸️ Escáner detenido'
    })


if __name__ == '__main__':
    socketio.run(app, debug=True, host='0.0.0.0', port=5000)