<script setup lang="ts">
import { computed } from 'vue'
import ArtIcon from './ArtIcon.vue'
import { quality, type Lot } from '@/core/workbench'

const props = defineProps<{ lot: Lot }>()
const emit = defineEmits<{ open: [lot: Lot] }>()
const status = computed(() => quality(props.lot))

function remaining(value: number | string | null, unit: string) {
  return value == null ? '未记录' : `${Number(value)} ${unit}`
}
</script>

<template>
  <button role="button" tabindex="0" class="lot-card" @tap="emit('open', lot)">
    <ArtIcon :name="lot.ingredient_name" food :size="48" />
    <view class="lot-info">
      <text class="lot-name strong">{{ lot.ingredient_name }}</text>
      <view class="amounts">
        <text>数量 {{ remaining(lot.current_count, lot.quantity_unit || '份') }}</text>
        <text>重量 {{ remaining(lot.current_weight_g, '克') }}</text>
      </view>
      <text class="location-line">{{ lot.storage_path }}</text>
      <text class="tag" :class="status.tone">{{ status.label }}</text>
    </view>
    <ArtIcon name="arrow" :size="16" />
  </button>
</template>
