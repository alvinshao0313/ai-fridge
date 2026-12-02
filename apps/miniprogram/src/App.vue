<script setup lang="ts">
// 根组件只加载共享视觉样式；不自动连接云端或执行数据库初始化。
</script>
<style lang="scss">
@import '@/styles/theme.scss';
/* H5 不存在原生 page 元素，补齐相同字体；字体由设备提供，不随包分发。 */
body,uni-page-body,uni-page-head{font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei','Noto Sans CJK SC',sans-serif;}
</style>
