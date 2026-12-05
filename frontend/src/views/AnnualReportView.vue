<template>
  <div class="annual-report-page">
    <AnnualReviewConsole />
    <WorkbenchView module-key="annual_report" />
  </div>
</template>

<script setup lang="ts">
import AnnualReviewConsole from './AnnualReviewConsole.vue'
import WorkbenchView from './WorkbenchView.vue'
</script>

<style scoped>
.annual-report-page { display: flex; flex-direction: column; gap: 8px; }
</style>
