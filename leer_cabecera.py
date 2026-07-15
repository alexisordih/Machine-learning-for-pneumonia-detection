import pydicom
ruta_placa_1 = "H:/20260710100706/RXR1HM0UP.dcm"
ruta_placa_2 = "H:/20260630194000/4EJBR6.dcm"

print("=========================================")
print("        CABECERA DEL EQUIPO 1")
print("=========================================")
dicom1 = pydicom.dcmread(ruta_placa_1)
print(dicom1)

print("\n\n=========================================")
print("        CABECERA DEL EQUIPO 2")
print("=========================================")
dicom2 = pydicom.dcmread(ruta_placa_2)
print(dicom2)