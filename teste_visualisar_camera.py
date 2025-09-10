import usb1
import cv2
import numpy as np

VID = 0x0BDA
PID = 0x5830

jpeg_buffer = bytearray()
frame_count = 0

def on_transfer(transfer):
    global jpeg_buffer, frame_count
    status = transfer.getStatus()
    if status != usb1.TRANSFER_COMPLETED:
        print("Falha na transferência:", status)
        transfer.submit()
        return

    for packet in transfer.getISOBufferList():
        if not packet:
            continue

        # UVC header length está no primeiro byte
        header_len = packet[0]
        if header_len >= len(packet):
            continue

        payload = packet[header_len:]  # descarta header, guarda só JPEG
        if not payload:
            continue

        # print(f"[DEBUG] Pacote recebido: {len(payload)} bytes")

        jpeg_buffer.extend(payload)

        # Procura SOI (FFD8) e EOI (FFD9)
        start = jpeg_buffer.find(b'\xff\xd8')
        end   = jpeg_buffer.find(b'\xff\xd9')

        if start != -1:
            print(f"[DEBUG] Encontrado SOI em offset {start}")

        if end != -1:
            print(f"[DEBUG] Encontrado EOI em offset {end}")

        if start != -1 and end != -1 and end > start:
            frame = jpeg_buffer[start:end+2]
            jpeg_buffer = jpeg_buffer[end+2:]  # descarta frame já usado

            frame_count += 1
            print(f"[DEBUG] Frame {frame_count} montado ({len(frame)} bytes)")

            # Decodifica
            np_arr = np.frombuffer(frame, dtype=np.uint8)
            img = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)

            if img is not None:
                cv2.imshow("P2 Pro - Tempo Real", img)
                cv2.waitKey(1)
            else:
                print(f"[ERRO] Frame {frame_count} inválido, salvando para análise...")
                with open(f"debug_frame_{frame_count}.jpg", "wb") as f:
                    f.write(frame)

    transfer.submit()


with usb1.USBContext() as context:
    handle = context.openByVendorIDAndProductID(VID, PID, skip_on_error=True)
    if handle is None:
        raise ValueError("Câmera não encontrada!")

    handle.claimInterface(1)
    handle.setInterfaceAltSetting(1, 7)

    transfer = handle.getTransfer(iso_packets=16)  # mais pacotes por frame
    transfer.setIsochronous(0x81, 5120 * 16)       # buffer maior
    transfer.setCallback(on_transfer)
    transfer.submit()

    print("Mostrando frames em tempo real (Ctrl+C para sair)")
    try:
        while True:
            context.handleEvents()
            cv2.waitKey(1)
    except KeyboardInterrupt:
        print("Encerrado pelo usuário.")
    finally:
        cv2.destroyAllWindows()