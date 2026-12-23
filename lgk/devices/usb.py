from pathlib import Path


def present(vendor: str, product: str) -> bool:
    for d in Path("/sys/bus/usb/devices").glob("*"):
        try:
            if ((d / "idVendor").read_text().strip() == vendor
                    and (d / "idProduct").read_text().strip() == product):
                return True
        except OSError:
            continue
    return False
