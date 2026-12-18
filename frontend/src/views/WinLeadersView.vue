<!--
  WinLeadersView — 窗口负责人电话维护
  - 分页查询 + 按部门/负责人/手机号搜索
  - 新建 / 编辑 / 删除
  - 超期提醒任务 (overdue.py) 按部门名称读取此表
-->
<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus } from '@element-plus/icons-vue'
import * as leaderApi from '@/api/winLeaders'
import { useTable } from '@/composables/useTable'
import { formatDateTime } from '@/utils/format'
import type { WinLeader } from '@/api/types'

const search = ref('')

const table = useTable<WinLeader>({
  fetcher: (params) => leaderApi.listWinLeaders({
    ...params,
    search: search.value.trim() || undefined,
  }),
  pageSize: 50,
})

function onSearch() {
  table.refresh()
}

onMounted(() => table.load())

// ---- 新建 / 编辑 ----
const dialogVisible = ref(false)
const editingId = ref<number | null>(null)

interface FormState {
  dept: string
  win_leader: string
  telphone: string
}

const empty = (): FormState => ({ dept: '', win_leader: '', telphone: '' })
const form = ref<FormState>(empty())

function openCreate() {
  editingId.value = null
  form.value = empty()
  dialogVisible.value = true
}

function openEdit(row: WinLeader) {
  editingId.value = row.id
  form.value = {
    dept: row.dept,
    win_leader: row.win_leader || '',
    telphone: row.telphone || '',
  }
  dialogVisible.value = true
}

async function submit() {
  const dept = form.value.dept.trim()
  const winLeader = form.value.win_leader.trim()
  const telphone = form.value.telphone.trim()
  if (!dept) {
    ElMessage.error('部门名称必填')
    return
  }
  if (telphone && !/^1\d{10}$/.test(telphone)) {
    ElMessage.error('手机号应为 11 位数字，或留空')
    return
  }
  const payload = { dept, win_leader: winLeader, telphone }
  try {
    if (editingId.value) {
      await leaderApi.updateWinLeader(editingId.value, payload)
      ElMessage.success('已更新')
    } else {
      await leaderApi.createWinLeader(payload)
      ElMessage.success('已创建')
    }
    dialogVisible.value = false
    table.load()
  } catch (e: any) {
    ElMessage.error(e.message)
  }
}

async function remove(row: WinLeader) {
  try {
    await ElMessageBox.confirm(`删除 "${row.dept}" 的窗口负责人信息?`, '确认', { type: 'warning' })
    await leaderApi.deleteWinLeader(row.id)
    ElMessage.success('已删除')
    table.load()
  } catch { /* cancel */ }
}
</script>

<template>
  <div class="page-container">
    <h2 class="page-title">窗口负责人</h2>
    <div class="panel">
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px">
        <el-input
          v-model="search"
          placeholder="搜索部门 / 负责人 / 手机号"
          clearable
          style="width:320px"
          @clear="onSearch"
          @keyup.enter="onSearch"
        />
        <el-button @click="onSearch">查询</el-button>
        <el-button type="primary" :icon="Plus" @click="openCreate">新建</el-button>
      </div>

      <el-empty v-if="!table.items.value.length && !table.loading.value" description="暂无窗口负责人信息" />
      <el-table v-else :data="table.items.value" v-loading="table.loading.value" size="small">
        <el-table-column prop="dept" label="部门" min-width="280" show-overflow-tooltip />
        <el-table-column label="负责人" min-width="140">
          <template #default="{ row }">{{ row.win_leader || '-' }}</template>
        </el-table-column>
        <el-table-column label="手机号" min-width="140">
          <template #default="{ row }">{{ row.telphone || '-' }}</template>
        </el-table-column>
        <el-table-column label="更新时间" min-width="180">
          <template #default="{ row }">{{ formatDateTime(row.updated_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="120" fixed="right">
          <template #default="{ row }">
            <el-button size="small" type="primary" link @click="openEdit(row)">编辑</el-button>
            <el-button size="small" type="danger" link @click="remove(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>

      <div v-if="table.total.value > 0" style="display:flex;justify-content:flex-end;margin-top:12px">
        <el-pagination
          :current-page="table.page.value"
          :page-size="table.pageSize.value"
          :total="table.total.value"
          layout="total, prev, pager, next"
          @current-change="table.onPageChange"
        />
      </div>
    </div>

    <el-dialog
      v-model="dialogVisible"
      :title="editingId ? '编辑窗口负责人' : '新建窗口负责人'"
      width="560px"
      destroy-on-close
    >
      <el-form label-width="100px">
        <el-form-item label="部门" required>
          <el-input v-model="form.dept" placeholder="部门全称，需与超期数据中的部门名称一致" />
        </el-form-item>
        <el-form-item label="负责人">
          <el-input v-model="form.win_leader" placeholder="窗口负责人姓名" />
        </el-form-item>
        <el-form-item label="手机号">
          <el-input v-model="form.telphone" maxlength="11" placeholder="11 位手机号，可留空" />
          <div style="font-size:12px;color:var(--muted);line-height:1.5;margin-top:4px">
            手机号可留空；为空时，超期短信任务会通知业务一科人工处理。
          </div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" @click="submit">{{ editingId ? '更新' : '创建' }}</el-button>
      </template>
    </el-dialog>
  </div>
</template>
