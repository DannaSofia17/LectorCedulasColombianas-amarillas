import re
from typing import Optional

import cv2
from dbr import *

from src.barcode.barcode_reader import DynamSoftBarcodeReaderOpts, DynamSoftBarcodeReader, AbstractBarcodeReader
from src.barcode.localities import LOCALITIES
from src.barcode.model import CardIdData, DocumentInfo, Location

COLOMBIAN_PDF417_DATA_LEN = 530
COLOMBIAN_PDF417_CODING = 'latin-1'


def strip_null(s: str) -> str:
    return s.split('\x00')[0]


class ColombianIdCardPdf417Decoder:
    def __init__(self, data: bytes):
        self.data = data

    def get_field(self, start_byte: int, end_byte: int) -> str:
        return strip_null(self.data[start_byte:end_byte].decode(COLOMBIAN_PDF417_CODING))

    def is_personal_data_field(self, field: str) -> bool:
        """Detecta si un campo es el de datos personales (formato: 0F20050717...)"""
        if len(field) < 2:
            return False
        # Debe empezar con dígito seguido de letra (género: M o F)
        return field[0].isdigit() and field[1] in ['M', 'F']

    def decode(self) -> Optional[CardIdData]:
        if bytes('PubDSK_', 'ascii') not in self.data:
            return None
        
        # Dividir por \x00 y filtrar elementos vacíos
        sp = [s for s in self.data.split(bytes("\x00", 'ascii')) if s]
        
        # Extraer campos basados en la estructura observada
        afis_code = sp[0].decode(COLOMBIAN_PDF417_CODING)[1:]  # Quitar el primer carácter 'I'
        finger_card = sp[1].decode(COLOMBIAN_PDF417_CODING).replace('PubDSK_', '')
        
        # El documento está en sp[2] - extraer los últimos 10 dígitos
        full_doc_field = sp[2].decode(COLOMBIAN_PDF417_CODING).strip()
        digits_only = ''.join(filter(str.isdigit, full_doc_field))
        doc_number = digits_only[-10:] if len(digits_only) >= 10 else digits_only
        
        # Apellidos y nombres
        last_name = sp[3].decode(COLOMBIAN_PDF417_CODING).strip()
        second_last_name = sp[4].decode(COLOMBIAN_PDF417_CODING).strip()
        first_name = sp[5].decode(COLOMBIAN_PDF417_CODING).strip()
        
        # Verificar si hay segundo nombre o si el siguiente campo es datos personales
        field_6 = sp[6].decode(COLOMBIAN_PDF417_CODING).strip()
        
        if self.is_personal_data_field(field_6):
            # No hay segundo nombre, sp[6] ya son los datos personales
            middle_name = ''
            personal_data = field_6
        else:
            # Hay segundo nombre
            middle_name = field_6
            personal_data = sp[7].decode(COLOMBIAN_PDF417_CODING)
        
        # Extraer datos personales
        gender = personal_data[1] if len(personal_data) > 1 else ''
        anno_nacimiento = personal_data[2:6] if len(personal_data) > 5 else ''
        mes_nacimiento = personal_data[6:8] if len(personal_data) > 7 else ''
        dia_nacimiento = personal_data[8:10] if len(personal_data) > 9 else ''
        codigo_departamento = personal_data[10:13] if len(personal_data) > 12 else ''
        codigo_municipio = personal_data[13:16] if len(personal_data) > 15 else ''
        blood_type = personal_data[16:18] if len(personal_data) > 17 else ''
        
        nombre_departamento, nombre_municipio = self.extract_departamento(
            codigo_departamento, codigo_municipio
        )
        
        return CardIdData(
            first_name=first_name,
            middle_name=middle_name,
            last_name=last_name,
            second_last_name=second_last_name,
            birth_date=f'{dia_nacimiento}-{mes_nacimiento}-{anno_nacimiento}',
            blood_type=blood_type,
            gender=gender,
            location=Location(
                department_code=codigo_departamento,
                municipality_code=codigo_municipio,
                department=nombre_departamento,
                municipality=nombre_municipio,
            ),
            document_info=DocumentInfo(
                document_number=doc_number,
                afis_code=afis_code,
                finger_card=finger_card,
            ),
        )

    @staticmethod
    def extract_departamento(codigo_departamento, codigo_municipio):
        nombre_departamento = ''
        nombre_municipio = ''
        for loc_tuple in LOCALITIES:
            if loc_tuple[0] == codigo_municipio and loc_tuple[1] == codigo_departamento:
                nombre_municipio = loc_tuple[2]
                nombre_departamento = loc_tuple[3]
        if nombre_municipio == '':
            nombre_municipio = 'No encontrado'
        if nombre_departamento == '':
            nombre_departamento = 'No encontrado'
        return nombre_departamento, nombre_municipio


def decode_file(image_path: str, license_key: str) -> CardIdData:
    opts = DynamSoftBarcodeReaderOpts(
        license_key=license_key,
        barcode_type=EnumBarcodeFormat.BF_PDF417,
        barcode_min_len=COLOMBIAN_PDF417_DATA_LEN,
    )
    reader: AbstractBarcodeReader = DynamSoftBarcodeReader(opts)
    img_data = cv2.imread(image_path)
    raw_data = reader.read(img_data)
    decoder = ColombianIdCardPdf417Decoder(raw_data)
    return decoder.decode()