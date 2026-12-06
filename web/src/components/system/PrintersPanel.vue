<script setup lang="ts">
// Printer connections at a glance (state from the printer_status KV and the live telemetry feed).
import { RouterLink } from 'vue-router'

import StatusPill from '@/components/ui/StatusPill.vue'
import { ago } from '@/lib/format'
import { usePrefs } from '@/stores/prefs'
import { useLive } from '@/stores/live'
import { displayStatus, STATUS_TONE, statusLabel, usePrinters } from '@/stores/printers'

const printers = usePrinters()
const live = useLive()
const prefs = usePrefs()

function lastSeen(at: string | undefined): string {
  return at ? `${ago(new Date(at).getTime(), live.now)} ago` : '—'
}
</script>

<template>
  <section class="panel" data-tour="system-printers">
    <div class="panel-head">
      <h2>Printers</h2>
      <span v-if="prefs.expert" class="panel-note">telemetry via MQTT / Moonraker</span>
      <span v-else class="panel-note">Is each printer connected, and when did it last report</span>
    </div>
    <div class="table-wrap">
      <table class="data printers">
        <thead>
          <tr>
            <th scope="col">Printer</th>
            <th scope="col">Connection</th>
            <th scope="col">State</th>
            <th scope="col">Camera</th>
            <th scope="col">{{ prefs.expert ? 'Telemetry' : 'Last report' }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="p in printers.list" :key="p.id" :data-testid="`system-printer-${p.id}`">
            <td>
              <RouterLink :to="{ path: '/live', query: { printer: p.id } }">{{ p.id }}</RouterLink>
              <span v-if="p.simulated" class="chip warn sim">SIM</span>
              <span class="detail">{{ p.model ? p.model.toUpperCase() : p.vendor }}<template v-if="prefs.expert"> · {{ p.protocol }}</template></span>
            </td>
            <td><StatusPill :tone="p.online ? 'ok' : 'danger'" :label="p.online ? 'Online' : 'Offline'" /></td>
            <td><StatusPill :tone="STATUS_TONE[displayStatus(p)]" :label="statusLabel(displayStatus(p))" /></td>
            <td>{{ p.camera ? 'Yes' : 'None' }}</td>
            <td class="num">{{ lastSeen(p.state?.observed_at) }}</td>
          </tr>
        </tbody>
      </table>
      <p v-if="!printers.list.length" class="empty">{{ printers.error || 'No printers configured.' }}</p>
    </div>
  </section>
</template>

<style scoped>
.printers {
  min-width: 0;
}
.printers td {
  white-space: nowrap;
}
.sim {
  margin-inline-start: 6px;
}
.detail {
  display: block;
  font-size: 12px;
  color: var(--muted);
}
</style>
