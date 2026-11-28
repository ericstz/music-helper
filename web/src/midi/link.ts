/** localhost reaches the PC over the USB cable (adb reverse, set up by the PC monitor: story E4). */
export function linkOf(hostname: string): 'usb' | 'wifi' {
  return hostname === 'localhost' || hostname === '127.0.0.1' ? 'usb' : 'wifi'
}
