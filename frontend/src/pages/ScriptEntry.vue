<script setup lang="ts">
import { ref } from 'vue'
import { type PluginPanelContext, usePanel } from '@auto-mas/host'
import ScriptPage from './ScriptPage.vue'
import SetupSource from '../features/script/SetupSource.vue'

const props = defineProps<{ panel: PluginPanelContext }>()
const panel = usePanel(props.panel)
const choosing = ref(panel.target.kind === 'setup')
</script>

<template>
  <SetupSource v-if="choosing" :panel="props.panel" @continue="choosing = false" />
  <ScriptPage v-else :panel="props.panel" />
</template>
