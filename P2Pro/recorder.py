import threading
import queue
import time
import pyaudio
import wave
import os
import logging
import cv2
import numpy as np

import P2Pro.util as util

log = logging.getLogger(__name__)


class AudioRecorder:
    def __init__(self, path):
        self.WAVE_OUTPUT_FILENAME = path + '.wav'
        self.CHUNK = 1024
        self.FORMAT = pyaudio.paInt16
        self.CHANNELS = 2
        self.RATE = 44100
        self.p = pyaudio.PyAudio()
        self.stream = self.p.open(format=self.FORMAT,
                                  channels=self.CHANNELS,
                                  rate=self.RATE,
                                  input=True,
                                  frames_per_buffer=self.CHUNK)
        self.wf = wave.open(self.WAVE_OUTPUT_FILENAME, 'wb')
        self.wf.setnchannels(self.CHANNELS)
        self.wf.setsampwidth(self.p.get_sample_size(self.FORMAT))
        self.wf.setframerate(self.RATE)
        self.recording = False
        self.thread = None

    def start(self):
        self.recording = True
        t = threading.Thread(target=self.record)
        t.start()
        self.thread = t

    def stop(self):
        self.recording = False
        self.thread.join()
        self.stream.stop_stream()
        self.stream.close()
        self.p.terminate()
        self.wf.close()

    def record(self):
        while self.recording:
            data = self.stream.read(self.CHUNK)
            self.wf.writeframes(data)


class VideoRecorder:
    def __init__(self, input_queue: queue.Queue, path: str, radiometry: bool = True, audio: bool = True):
        self.rec_running = False
        self.thread: threading.Thread = None

        self.input_queue = input_queue
        self.path = path
        self.with_radiometry = radiometry
        self.with_audio = audio

    def capture_still(self, path: str):
        # R-JPEG?
        pass

    def rec_thread(self):
        writer_rgb = None
        writer_therm = None
        proc_audio = None
        initialized = False

        try:
            while self.rec_running:
                try:
                    frame = self.input_queue.get(True, 0.2)
                except queue.Empty:
                    continue # Keep waiting for a frame while rec_running is true

                # First frame has arrived, initialize everything
                if not initialized:
                    log.info("First frame received, initializing writers...")
                    rgb_resolution = frame['rgb_data'].shape
                    fps = 25.0 # Assuming FPS

                    # RGB Video Writer
                    rgb_path = self.path + '.mp4'
                    fourcc_rgb = cv2.VideoWriter_fourcc(*'mp4v')
                    writer_rgb = cv2.VideoWriter(rgb_path, fourcc_rgb, fps, (rgb_resolution[1], rgb_resolution[0]), isColor=True)
                    if not writer_rgb.isOpened():
                        log.error("Could not open RGB video writer")
                        break # Exit thread

                    record_radiometry = self.with_radiometry and frame.get('thermal_data') is not None
                    if self.with_radiometry and not record_radiometry:
                        log.warning("Radiometry recording was enabled, but frame contains no thermal data.")

                    if record_radiometry:
                        therm_resolution = frame['thermal_data'].shape
                        therm_path = self.path + '.therm.mkv'
                        fourcc_therm = cv2.VideoWriter_fourcc(*'FFV1')
                        writer_therm = cv2.VideoWriter(therm_path, fourcc_therm, fps, (therm_resolution[1], therm_resolution[0]), isColor=False)
                        if not writer_therm.isOpened():
                            log.error("Could not open thermal video writer")
                            record_radiometry = False

                    if self.with_audio:
                        proc_audio = AudioRecorder(self.path)
                        proc_audio.start()
                    
                    initialized = True
                    log.info("Writers initialized.")

                # Write frames
                try:
                    bgr_frame = cv2.cvtColor(frame['rgb_data'], cv2.COLOR_RGB2BGR)
                    writer_rgb.write(bgr_frame)

                    if writer_therm:
                        writer_therm.write(frame['thermal_data'].astype(np.uint16))
                except Exception as e:
                    log.error(f"Error writing frame: {e}", exc_info=True)

        finally:
            if proc_audio:
                proc_audio.stop()

            if writer_rgb:
                writer_rgb.release()
                log.info(f"Recording finished. Main video file saved to: {self.path + '.mp4'}")

            if writer_therm:
                writer_therm.release()
                log.info(f"Thermal data saved to: {self.path + '.therm.mkv'}")
            
            if self.with_audio and proc_audio:
                log.info(f"Audio saved to: {self.path + '.wav'}")


    def start(self):
        log.info(f"Starting video recording. Files will be saved with prefix '{self.path}'...")
        self.rec_running = True
        self.rec_thread = threading.Thread(target=self.rec_thread)
        self.rec_thread.start()

    def stop(self):
        self.rec_running = False
        log.info(f"Stopping video recording...")
        self.rec_thread.join()
