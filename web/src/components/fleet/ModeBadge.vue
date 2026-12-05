<script setup lang="ts">
// A printer's operating mode: Farm (LAN), the farm drives it; Bambu App (Cloud), the owner prints from Bambu's apps
// and the farm leaves it alone. Shown on Bambu printers only (the mode is LAN Only Mode on their screen).
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import type { Printer } from '@/lib/types'

const props = defineProps<{ printer: Printer }>()
const { t } = useI18n()
const cloud = computed(() => props.printer.op_mode === 'cloud')
</script>

<template>
  <span v-if="printer.vendor === 'bambu'" class="mode" :class="cloud ? 'cloud' : 'farm'" data-testid="mode-badge" :data-mode="cloud ? 'cloud' : 'farm'">
    {{ cloud ? t('printerMode.cloud') : t('printerMode.farm') }}
  </span>
</template>

<style scoped>
.mode {
  display: inline-flex;
  align-items: center;
  padding: 1px 8px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 600;
  white-space: nowrap;
  border: 1px solid var(--border-strong);
  color: var(--muted);
}
.mode.cloud {
  border-color: var(--accent-line);
  background: var(--accent-bg);
  color: var(--text);
}
</style>
