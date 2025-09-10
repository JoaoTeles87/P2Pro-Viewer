import logging
import queue
import time
from typing import Union

import cv2
import numpy as np
import usb1

log = logging.getLogger(__name__)

class Video:
    def __init__(self, handle: usb1.USBDeviceHandle):
        if handle is None:
            raise ValueError("USB device handle cannot be None.")
        self._handle = handle
        self.frame_queue = [queue.Queue(1) for _ in range(2)]
        self.video_running = False

        self._jpeg_buffer = bytearray()
        self._frame_counter = 0
        self._active_transfers = []

    def _on_transfer_callback(self, transfer):
        try:
            if not self.video_running:
                return

            status = transfer.getStatus()
            if status != usb1.TRANSFER_COMPLETED:
                if status != usb1.TRANSFER_CANCELLED:
                    log.warning(f"Transfer failed with status: {status}")
                return

            for packet in transfer.getISOBufferList():
                if not packet:
                    continue

                header_len = packet[0]
                if header_len >= len(packet):
                    continue

                payload = packet[header_len:]
                if not payload:
                    continue

                self._jpeg_buffer.extend(payload)

            start = self._jpeg_buffer.find(b'\xff\xd8')
            end = self._jpeg_buffer.find(b'\xff\xd9')

            if start != -1 and end != -1 and end > start:
                frame_data = self._jpeg_buffer[start:end + 2]
                self._jpeg_buffer = self._jpeg_buffer[end + 2:]
                self._frame_counter += 1

                np_arr = np.frombuffer(frame_data, dtype=np.uint8)
                img = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)

                if img is not None:
                    frame_obj = {
                        "frame_num": self._frame_counter,
                        "rgb_data": img,
                        "yuv_data": None,
                        "thermal_data": None
                    }
                    for q in self.frame_queue:
                        if q.full():
                            q.get(False)
                        q.put(frame_obj)
                else:
                    log.error(f"Invalid frame {self._frame_counter}")

            if self.video_running:
                transfer.submit()
        except Exception as e:
            log.error(f"Error in transfer callback: {e}")

    def open(self):
        try:
            self._handle.claimInterface(1)
            self._handle.setInterfaceAltSetting(1, 7)

            num_transfers = 8
            transfer_size = 32 * 512
            for _ in range(num_transfers):
                transfer = self._handle.getTransfer(iso_packets=32)
                transfer.setIsochronous(0x81, transfer_size)
                transfer.setCallback(self._on_transfer_callback)
                transfer.submit()
                self._active_transfers.append(transfer)

            self.video_running = True
            log.info("Video stream started.")

            # The handleEvents loop is now managed by the central camera object
            # This thread will just keep running until stop() is called.
            while self.video_running:
                time.sleep(0.1)

        except Exception as e:
            log.error(f"An error occurred in the video thread: {e}")
        finally:
            self.stop()
            log.info("Video stream stopped.")

    def stop(self):
        if not self.video_running:
            return
            
        log.info("Stopping video stream...")
        self.video_running = False

        for transfer in self._active_transfers:
            if transfer.isSubmitted():
                try:
                    transfer.cancel()
                except usb1.USBError as e:
                    log.debug(f"Ignoring error while cancelling transfer: {e}")
        self._active_transfers.clear()

        try:
            self._handle.releaseInterface(1)
        except usb1.USBError as e:
            log.debug(f"Ignoring error releasing interface: {e}")