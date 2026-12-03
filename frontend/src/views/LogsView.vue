<!--
  LogsView — 执行日志
  - 分页 (useTable composable, 与后端 /api/logs 的 limit/offset 对接)
  - 筛选: task_ref / status
  - 详情弹窗 (复用 LogTerminal)
  - 实时推送: new_log 时自动刷新当前页 (若在首页)
-->
<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { listLogFiles, listLogs, readLogFile, type LogFileContent, type LogFileInfo } from '@/api/logs'
import { useTable } from '@/composables/useTable'
import { useSocketListener } from '@/composables/useSocket'
import StatusTag from '@/components/StatusTag.vue'
import LogTerminal from '@/components/LogTerminal.vue'
import { copyToClipboard } from '@/utils/clipboard'
import { formatDateTime, formatDuration } from '@/utils/format'
import type { TaskLog } from '@/api/types'

const activeTab = ref<'executions' | 'files'>('executions')
const filterRef = ref('')
const filterStatus = ref('')

const table = useTable<TaskLog>({
  fetcher: (params) => listLogs({
    ...params,
    task_ref: filterRef.value || undefined,
    status: filterStatus.value || undefined,
  }),
  pageSize: 50,
})

function onSearch() { table.refresh() }

// 详情
const terminalVisible = ref(false)
const selectedLog = ref<TaskLog | null>(null)
function showDetail(row: TaskLog) {
  selectedLog.value = row
  terminalVisible.value = true
}

function triggerLabel(t: string) {
  return { interval: '间隔', cron: 'Cron', manual: '手动' }[t] || t
}

// 收到新日志事件 + 当前在第一页 → 刷新, 让用户即时看到
useSocketListener('new_log', () => {
  if (table.page.value === 1) {
    table.load()
  }
})

onMounted(() => table.load())

// 文件日志
const logFiles = ref<LogFileInfo[]>([])
const selectedFile = ref('')
const tailLines = ref(200)
const fileLoading = ref(false)
const fileContent = ref<LogFileContent | null>(null)

async function loadLogFiles() {
  try {
    logFiles.value = await listLogFiles()
    if (!selectedFile.value && logFiles.value.length > 0) {
      selectedFile.value = logFiles.value[0].name
    }
    if (selectedFile.value) {
      await loadFileContent()
    }
  } catch {
    ElMessage.error('获取日志文件列表失败')
  }
}

async function loadFileContent() {
  if (!selectedFile.value) return
  fileLoading.value = true
  try {
    fileContent.value = await readLogFile(selectedFile.value, tailLines.value)
  } catch {
    ElMessage.error('读取日志文件失败')
  } finally {
    fileLoading.value = false
  }
}

async function copyFileContent() {
  if (!fileContent.value?.content) return
  try {
    await copyToClipboard(fileContent.value.content)
    ElMessage.success('日志已复制到剪贴板')
  } catch {
    ElMessage.error('复制失败')
  }
}

watch(activeTab, (tab) => {
  if (tab === 'files' && logFiles.value.length === 0) {
    loadLogFiles()
  }
})
</script>

<template>
  <div class="page-container">
    <h2 class="page-title">执行日志</h2>
    <el-tabs v-model="activeTab">
      <el-tab-pane label="执行记录" name="executions">
        <div class="panel">
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px">
        <el-input
          v-model="filterRef"
          placeholder="按 task_ref 过滤"
          clearable
          style="width:280px"
          @clear="onSearch"
          @keyup.enter="onSearch"
        />
        <el-select v-model="filterStatus" placeholder="状态" clearable style="width:140px" @change="onSearch" @clear="onSearch">
          <el-option label="成功" value="success" />
          <el-option label="失败" value="failed" />
          <el-option label="运行中" value="running" />
        </el-select>
        <el-button @click="onSearch">查询</el-button>
      </div>

      <el-empty v-if="!table.items.value.length && !table.loading.value" description="暂无日志" />
      <el-table v-else :data="table.items.value" v-loading="table.loading.value" size="small">
        <el-table-column prop="task_name" label="任务" min-width="160" />
        <el-table-column label="ref" min-width="200" show-overflow-tooltip>
          <template #default="{ row }"><code>{{ row.task_ref }}</code></template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }"><StatusTag :status="row.status" /></template>
        </el-table-column>
        <el-table-column label="触发" width="100">
          <template #default="{ row }">{{ triggerLabel(row.trigger_type) }}</template>
        </el-table-column>
        <el-table-column label="第几次" width="80">
          <template #default="{ row }">#{{ row.attempt }}</template>
        </el-table-column>
        <el-table-column label="耗时" width="100">
          <template #default="{ row }">{{ formatDuration(row.duration) }}</template>
        </el-table-column>
        <el-table-column label="开始" min-width="180">
          <template #default="{ row }">{{ formatDateTime(row.started_at) }}</template>
        </el-table-column>
        <el-table-column prop="error" label="错误" min-width="200" show-overflow-tooltip />
        <el-table-column label="操作" width="100" fixed="right">
          <template #default="{ row }">
            <el-button size="small" type="primary" link @click="showDetail(row)">详情</el-button>
          </template>
        </el-table-column>
      </el-table>

      <div v-if="table.total.value > 0" style="display:flex;justify-content:flex-end;margin-top:12px">
        <el-pagination
          :current-page="table.page.value"
          :page-size="table.pageSize.value"
          :total="table.total.value"
          :page-sizes="[20, 50, 100, 200]"
          layout="total, sizes, prev, pager, next, jumper"
          @current-change="table.onPageChange"
          @size-change="table.onPageSizeChange"
        />
      </div>
        </div>
      </el-tab-pane>

      <el-tab-pane label="文件日志" name="files">
        <div class="panel">
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:12px">
            <el-select v-model="selectedFile" placeholder="选择日志文件" style="width:240px" @change="loadFileContent">
              <el-option v-for="f in logFiles" :key="f.name" :label="f.name" :value="f.name" />
            </el-select>
            <el-select v-model="tailLines" style="width:130px" @change="loadFileContent">
              <el-option label="最近 100 行" :value="100" />
              <el-option label="最近 200 行" :value="200" />
              <el-option label="最近 500 行" :value="500" />
              <el-option label="最近 1000 行" :value="1000" />
            </el-select>
            <el-button :loading="fileLoading" @click="loadFileContent">刷新</el-button>
            <el-button :disabled="!fileContent?.content" @click="copyFileContent">复制</el-button>
            <span v-if="fileContent" style="margin-left:auto;color:#888;font-size:12px">
              共 {{ fileContent.total_lines }} 行（显示末尾 {{ Math.min(fileContent.lines, fileContent.total_lines) }} 行）
            </span>
          </div>

          <el-empty v-if="!logFiles.length && !fileLoading" description="暂无日志文件" />
          <pre v-else v-loading="fileLoading" class="file-log-viewer">{{ fileContent?.content || '日志文件为空' }}</pre>
        </div>
      </el-tab-pane>
    </el-tabs>

    <el-dialog
      v-model="terminalVisible"
      :title="`日志详情: ${selectedLog?.task_name ?? ''}`"
      width="820px"
      destroy-on-close
    >
      <LogTerminal :log="selectedLog" />
    </el-dialog>
  </div>
</template>

<style scoped>
.file-log-viewer {
  margin: 0;
  padding: 14px 16px;
  min-height: 360px;
  max-height: 65vh;
  overflow: auto;
  background: #0a0a0a;
  color: #e5e5e5;
  border: 1px solid #222;
  border-radius: 8px;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 12.5px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-all;
}
</style>
