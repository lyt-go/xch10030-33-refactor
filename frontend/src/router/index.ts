import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import RestoreDashboard from '@/views/RestoreDashboard.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'
import AnnualReportView from '@/views/AnnualReportView.vue'
import AnnualReviewConsole from '@/views/AnnualReviewConsole.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/dashboard', name: 'dashboard', component: RestoreDashboard },
    // 年度报告模块页：年报核对发布台（统计引用/外部核对/签页接续/发布复算）+ 共享工作台。
    { path: '/annual_report', name: 'annual-report', component: AnnualReportView },
    { path: '/annual-review', name: 'annual-review-console', component: AnnualReviewConsole },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
