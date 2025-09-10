import threading
import time
import logging

import P2Pro.camera
import P2Pro.video
import P2Pro.P2Pro_cmd as P2Pro_CMD
import P2Pro.recorder

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)


def usb_event_thread_func(context, stop_event):
    log.info("USB event thread started.")
    while not stop_event.is_set():
        try:
            context.handleEventsTimeout(1)
        except Exception as e:
            log.error(f"Error in USB event thread: {e}")
            break
    log.info("USB event thread finished.")


def main():
    cam = None
    vid = None
    rec = None
    video_thread = None
    usb_thread = None
    stop_event = threading.Event()

    try:
        log.info("Initializing camera...")
        cam = P2Pro.camera.Camera()
        handle = cam.get_handle()
        context = cam.get_context()

        log.info("Sending preview start command...")
        cam_cmd_starter = P2Pro_CMD.P2Pro(handle)
        cam_cmd_starter.preview_start()

        log.info("Starting USB event thread...")
        usb_thread = threading.Thread(target=usb_event_thread_func, args=(context, stop_event))
        usb_thread.start()

        log.info("Starting video stream thread...")
        vid = P2Pro.video.Video(handle)
        video_thread = threading.Thread(target=vid.open)
        video_thread.start()

        time.sleep(2)
        if not vid.video_running:
            raise RuntimeError("Video stream failed to start.")

        log.info("Initializing recorder and camera commands...")
        rec = P2Pro.recorder.VideoRecorder(vid.frame_queue[1], "test")
        rec.start()

        cam_cmd = P2Pro_CMD.P2Pro(handle)
        cam_cmd.pseudo_color_set(0, P2Pro_CMD.PseudoColorTypes.PSEUDO_IRON_RED)
        log.info(f"Pseudo color set. Current: {cam_cmd.pseudo_color_get()}")
        log.info(f"Gain Sel: {cam_cmd.get_prop_tpd_params(P2Pro_CMD.PropTpdParams.TPD_PROP_GAIN_SEL)}")
        log.info(f"Device PN: {cam_cmd.get_device_info(P2Pro_CMD.DeviceInfoType.DEV_INFO_GET_PN)}")

        log.info("Recording for 5 seconds...")
        time.sleep(5)

        log.info("Stopping recorder...")
        rec.stop()

        log.info("Main thread running. Press Ctrl+C to exit.")
        while True:
            time.sleep(1)

    except KeyboardInterrupt:
        log.info("Keyboard interrupt received. Shutting down.")
    except Exception as e:
        log.error(f"An unexpected error occurred: {e}", exc_info=True)
    finally:
        log.info("Starting cleanup...")
        stop_event.set()

        if rec and rec.rec_running:
            log.info("Stopping recorder...")
            rec.stop()
        
        if vid and vid.video_running:
            log.info("Stopping video stream...")
            vid.stop()

        if video_thread and video_thread.is_alive():
            log.info("Waiting for video thread to join...")
            video_thread.join(timeout=2)

        if usb_thread and usb_thread.is_alive():
            log.info("Waiting for USB event thread to join...")
            usb_thread.join(timeout=2)
        
        if cam:
            cam.close()
        
        log.info("Cleanup complete. Exiting.")

if __name__ == "__main__":
    main()
