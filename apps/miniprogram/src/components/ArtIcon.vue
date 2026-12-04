<script setup lang="ts">
import {computed} from 'vue'
import registry from '@/assets/icon-manifest.json'
const props=withDefaults(defineProps<{name:string; food?:boolean; size?:number}>(),{food:false,size:24})
const src=computed(()=>((props.food?registry.foods:registry.ui) as Record<string,string>)[props.name]||registry.ui.unknown)
</script>
<template><image class="art-icon" :src="src" :style="{width:size+'px',height:size+'px'}" mode="aspectFit" aria-hidden="true" /></template>
<style scoped>.art-icon{display:inline-block;vertical-align:middle;flex-shrink:0}</style>
