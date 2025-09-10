import usb1
import logging

log = logging.getLogger(__name__)

P2Pro_usb_id = (0x0bda, 0x5830)  # VID, PID

class Camera:
    def __init__(self):
        self._context = usb1.USBContext()
        self._handle = self._context.openByVendorIDAndProductID(
            P2Pro_usb_id[0], P2Pro_usb_id[1], skip_on_error=True
        )
        if self._handle is None:
            raise ConnectionError("Could not find P2 Pro camera module. Is it connected and is libusbk driver installed?")
        log.info("Found P2 Pro camera module.")

    def get_handle(self):
        return self._handle

    def get_context(self):
        return self._context

    def close(self):
        log.info("Closing USB camera handle.")
        if self._handle:
            try:
                self._handle.close()
            except usb1.USBError as e:
                log.error(f"Error closing handle: {e}")
        if self._context:
            self._context.close()
        log.info("USB context closed.")
