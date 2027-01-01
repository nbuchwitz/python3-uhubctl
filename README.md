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

## Create hub and enumerate attached ports
```python
from uhubctl import Hub

hub = Hub("1-1", enumerate_ports=True)

# Iterate all ports
for port in hub.ports:
    print(f"Found port: {port}")

# Get port by port number
port_2 = hub.find_port(2)
print(f"The status of port 2 is {port_2.status}")
```

## Manually specify hub and port

```python
from uhubctl import Hub, Port

hub = Hub("1-1")
hub.add_port(1)
```

## Control ports

```python
from uhubctl import Hub, Port

hub = Hub("1-1")
port = hub.add_port(1)

print("Switch port 1-1.1 off")
port.status = False

print("Switch port 1-1.1 on")
port.status = True

print("Get port 1-1.1 status")
print(port.status)
```

## Device details

```python
import uhubctl

hubs = uhubctl.discover_hubs()

for hub in hubs:
    print(f"Found hub: {hub}")

    for port in hub.ports:
        print(f"   Found port: {port}")
        
        # You can use the optional argument `cached_results=False` for each of 
        # these 3 methods in order to invalidate the internal cache,
        # which is used for performance reasons
        print(f"      Description: {port.description()}")
        print(f"      Vendor ID: {port.vendor_id()}")
        print(f"      Product ID: {port.product_id()}")
```

## Errors

`UsbHubError` is raised if uhubctl fails, the hub or port does not exist or the port did not switch.

```python
from uhubctl import Hub, UsbHubError

try:
    Hub("1-1").add_port(1).status = False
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
