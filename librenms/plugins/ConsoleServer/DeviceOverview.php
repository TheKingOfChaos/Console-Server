<?php

/**
 * LibreNMS plugin: a "Switch" box on the Overview page of console server devices.
 *
 * Shows the switch and port the device is plugged into, from the LLDP links that
 * LibreNMS's discovery-protocols module stores (read from LLDP-MIB).
 * Install: copy this directory to <librenms>/app/Plugins/ConsoleServer (docs/librenms.md).
 */

namespace App\Plugins\ConsoleServer;

use App\Models\Device;
use App\Models\User;
use App\Plugins\Hooks\DeviceOverviewHook;

class DeviceOverview extends DeviceOverviewHook
{
    /**
     * Only console server devices get the box.
     */
    public function authorize(User $user, Device $device): bool
    {
        return $device->os === 'consoleserver';
    }

    /**
     * The device's active LLDP links (normally one: the switch port) for the view.
     */
    public function data(Device $device): array
    {
        return [
            'title' => 'Switch',
            'device' => $device,
            'links' => $device->links()->where('active', 1)->with(['port', 'remoteDevice', 'remotePort'])->get(),
            'neighboursUrl' => url('device/' . $device->device_id . '/neighbours'),
        ];
    }
}
