<script setup lang="ts">
import { ref } from 'vue'
import { onPageScroll } from '@dcloudio/uni-app'
import Workbench from '@/components/Workbench.vue'

const workbench = ref<InstanceType<typeof Workbench> | null>(null)
onPageScroll(({ scrollTop }) => workbench.value?.recordScroll(scrollTop))
</script>
<template><Workbench ref="workbench" /></template>
