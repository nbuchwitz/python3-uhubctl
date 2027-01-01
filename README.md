# Python wrapper for uhubctl

Switch the power of USB ports from Python, either with the Linux kernel or with
[uhubctl](https://github.com/mvp/uhubctl).

# Installation

```shell
pip install uhubctl
```

Requires Python 3.9 or later. Systems other than Linux 6.0 or later also need
[uhubctl](https://github.com/mvp/uhubctl#compiling), which has to be installed separately.

Most hubs cannot switch the power of single ports. See the
[list of supported hubs](https://github.com/mvp/uhubctl#compatible-usb-hubs).

# Examples

## Discover all usable USB hubs

```python
import uhubctl

hubs = uhubctl.discover_hubs()

for hub in hubs:
    print(f"Found hub: {hub}")

    for port in hub.ports:
        print(f"   Found port: {port}")
```

## Ports of a hub
```python
from uhubctl import Hub

hub = Hub("1-1")

# Iterate all ports
for port in hub.ports:
    print(f"Found port: {port}")

# Get port by port number
port_2 = hub.find_port(2)
print(f"The status of port 2 is {port_2.status}")
```

The ports are discovered on first use. To use only some of them, add them first:

```python
from uhubctl import Hub

hub = Hub("1-1")
hub.add_port(1)
```

## Control ports

```python
from uhubctl import Port

port = Port.from_path("1-1.1")

print("Switch port 1-1.1 off")
port.off()

print("Switch port 1-1.1 on")
port.on()

print("Switch port 1-1.1 off and on again after 5 seconds")
port.cycle(delay=5)

print("Get port 1-1.1 status")
print(port.status)
```

In a test setup, use a `with` block. It restores the previous status, even if the test fails:

```python
from uhubctl import Port

port = Port.from_path("1-1.1")

with port.powered_off():
    print("Port 1-1.1 is off")

with port.powered_on():
    device = port.wait_for_device(timeout=10)
    print(f"Found {device.description}")
```

`wait_for_device()` raises `UsbHubError` if no device shows up in time. On a USB 2/3 hub, USB 3 devices show
up at the path of the USB 3 half.

Do not switch the same port from several threads or processes at once.

## Device details

```python
import uhubctl

hubs = uhubctl.discover_hubs()

for hub in hubs:
    print(f"Found hub: {hub}")

    for port in hub.ports:
        device = port.device

        if device is None:
            print(f"   {port} is empty")
        else:
            print(f"   {port}: {device.vendor_id:04x}:{device.product_id:04x} {device.description}")
```

`port.device` always queries the port. `port.vendor_id()`, `port.product_id()` and `port.description()` are
cached unless called with `cached_results=False`.

## Errors

`UsbHubError` is raised if uhubctl fails, the hub or port does not exist or the port did not switch.

```python
from uhubctl import Port, UsbHubError

try:
    Port.from_path("1-1.1").off()
except UsbHubError as exc:
    print(f"Could not switch the port: {exc}")
```

# Kernel or uhubctl

The kernel is used if it can switch ports, and uhubctl otherwise. If uhubctl is installed, it is also used

- on a Raspberry Pi 4 or 5, as the kernel does not know which of their hubs belong together
- if the user has no permission to switch the port with the kernel

To choose one yourself, pass it to `Hub`, `discover_hubs` or `Port.from_path`:

```python
from uhubctl import Hub, Sysfs, UHubCtl

hub = Hub("1-1", backend=Sysfs())
other_hub = Hub("2-1", backend=UHubCtl())
```

Switching ports needs root or the [udev rules of uhubctl](https://github.com/mvp/uhubctl#linux-usb-permissions),
which also cover the kernel. With the kernel, `discover_hubs()` also lists hubs without write access. It is
unknown if they can switch the power, so their ports cannot be switched off.

# FAQ

### How can I specify the path to `uhubctl`

```python
from uhubctl import Hub, UHubCtl, discover_hubs

backend = UHubCtl(["sudo", "/usr/local/bin/uhubctl"])

hub = Hub("1-1", backend=backend)
hubs = discover_hubs(backend=backend)
```

The variable `uhubctl.utils.UHUBCTL_BINARY` is deprecated. Changing it also selects uhubctl.

### How can I change the timeout

uhubctl has 60 seconds to finish. Many unresponsive devices can take longer:

```python
backend = UHubCtl(timeout=120)
```

The kernel has no timeout.
