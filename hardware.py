"""Pi 전용 라이브러리는 해당 장치를 선택했을 때만 읽는다."""
from contextlib import ExitStack
from PIL import Image


class PiCamera:
    def __init__(self):
        self.device = None

    def preview(self):
        if self.device is None:
            from picamera2 import Picamera2
            self.device = Picamera2()
            preview = self.device.create_preview_configuration(
                main={"size": (640, 480), "format": "BGR888"}, buffer_count=3
            )
            self.still = self.device.create_still_configuration(main={"size": (2592, 1944)})
            self.device.configure(preview)
            self.device.options["quality"] = 95
            self.device.start()
        return Image.fromarray(self.device.capture_array("main"))

    def capture(self, path):
        if self.device is None:
            raise RuntimeError("카메라 준비 중입니다.")
        self.device.switch_mode_and_capture_file(self.still, str(path))

    def close(self):
        if self.device is not None:
            self.device.close()
            self.device = None


class DemoCamera:
    def preview(self):
        from artwork import example
        return example()

    def capture(self, path):
        self.preview().save(path, quality=95)

    def close(self):
        pass


class Buttons:
    """시작할 때 이미 눌린 버튼은 한 번 놓아야 활성화된다."""
    def __init__(self):
        self.samples = [None] * 3
        self.changed = [0.0] * 3
        self.down = [None] * 3
        self.power_start = None

    def poll(self, states, now):
        for i, value in enumerate(states):
            if value != self.samples[i]:
                self.samples[i] = value
                self.changed[i] = now
            if value == self.down[i] or now - self.changed[i] < 0.04:
                continue
            if self.down[i] is None and value:
                continue
            self.down[i] = value
            if i == 0:
                if value:
                    self.power_start = self.changed[i]
                elif self.power_start is not None:
                    held = self.changed[i] - self.power_start
                    self.power_start = None
                    yield "power" if held >= 3 else "restart"
            elif value:
                yield "capture" if i == 1 else "send"
        if self.power_start is not None and states[0] and now - self.power_start >= 3:
            self.power_start = None
            yield "power"


class Feedback:
    def __init__(self):
        self.sound_until = self.flash_until = self.fail_until = 0.0
        self.error = False

    def shutter(self, now):
        self.fail_until = 0
        self.sound_until = now + 3
        self.flash_until = now + 0.45

    def failed(self, now):
        self.error = True
        self.fail_until = now + 3

    def signals(self, now, shooting=False):
        red = not self.error or int(now * 4) % 2 == 0
        green = int(now * 8) % 2 == 0 if now < self.fail_until else shooting or now < self.flash_until
        return red, green, now < self.sound_until


class Board:
    def __init__(self, power_pin):
        from gpiozero import Button, LED, PWMOutputDevice
        self.buttons = Buttons()
        self.last = None
        with ExitStack() as stack:
            self.keys = [stack.enter_context(Button(i, pull_up=True)) for i in (power_pin, 27, 22)]
            self.red = stack.enter_context(LED(23))
            self.green = stack.enter_context(LED(24))
            self.sound = stack.enter_context(PWMOutputDevice(18, frequency=220))
            self.devices = stack.pop_all()

    def poll(self, now):
        return self.buttons.poll([k.is_pressed for k in self.keys], now)

    def write(self, signals):
        if self.last != signals:
            red, green, sound = signals
            self.red.value = red
            self.green.value = green
            self.sound.value = 0.5 if sound else 0
            self.last = signals

    def close(self):
        self.write((False, False, False))
        self.devices.close()
