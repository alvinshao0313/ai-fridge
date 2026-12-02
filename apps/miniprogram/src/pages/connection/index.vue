<script setup lang="ts">
import {ref} from 'vue'
import ModeNotice from '@/components/ModeNotice.vue'
import {appConfig} from '@/config'
import {session,connectSettings,useDemo} from '@/services/session'
import {probe,pending,writing,message} from '@/services/kitchen'
import {request} from '@/services/request'
const endpoint=ref(session.endpoint||(pending.value?.target.startsWith('cloud:')?pending.value.target.slice(6):'')),password=ref(''),checking=ref(false),error=ref(''),info=ref('')
async function connect(){if(checking.value||writing.value)return;error.value='';info.value='';checking.value=true;try{
 connectSettings(endpoint.value,password.value);password.value=''
 const build=await request<{commit:string;database_backend:string}>({url:'/health/build',root:true})
 if(build.database_backend!=='cloudbase_http')throw new Error('目标不是已验收的 cloudbase_http 后端，请核对函数地址')
 const ready=await probe();if(ready.status!=='ok'||ready.backend!=='cloudbase_http'||ready.schema_version!=='cloudbase_http_v1')throw new Error('数据库就绪检查未通过，请核对服务版本')
 session.connected=true;info.value=`连接成功 · ${ready.ingredient_count} 种食材 · 后端 ${build.commit.slice(0,7)}`
}catch(e){error.value=message(e)}finally{checking.value=false}}
function demo(){if(writing.value)return;useDemo();password.value='';info.value='已切换演示，所有数据仅存本机';error.value=''}
function inventory(){uni.switchTab({url:'/pages/inventory/index'})}
</script>
<template>
 <view class="page"><ModeNotice/><view class="eyebrow">CONNECTION / 私有联调</view><view class="page-title">选择测试环境</view>
 <view class="card"><view>演示厨房</view><view class="hint">无需 AppID、后端地址或口令。数据只在本机保存，绝不自动同步到云端。</view><button class="button-secondary" :disabled="writing" @tap="demo">使用演示厨房</button></view>
 <view v-if="appConfig.privateTest" class="card"><view>连接自己的云端测试厨房</view><view class="note warning">仅用于你本人开发者工具中的私有联调。不要分发此包或共享口令，正式小程序登录尚未接入。</view>
 <view class="label">HTTPS 函数入口</view><input class="field" v-model="endpoint" placeholder="https://环境默认域名/函数路由" :disabled="checking||writing"/><view class="hint">填写能访问 /health/build 的 CloudBase HTTP 函数入口。不要填数据库 IP、PostgREST 网关或末尾的 /api/v1；不自动猜测路由。</view>
 <view class="label">AI Fridge 临时测试口令</view><input class="field" v-model="password" password placeholder="AI_FRIDGE_TEST_TOKEN，仅本次会话" :disabled="checking||writing"/><view class="hint">只在内存使用；不会写进包、缓存或日志。这里绝不能填写 CloudBase API Key 或数据库密码。</view><button class="button-primary" :loading="checking" :disabled="checking||writing" @tap="connect">检查连接与数据库</button></view>
 <view v-else class="note">当前是默认演示构建，不开放云端口令入口。正式多用户登录接入前不公开发布。</view>
 <view v-if="error" class="error">{{error}}</view><view v-if="info" class="note">{{info}}</view><button class="button-secondary" @tap="inventory">返回食材库存</button>
 <view class="footer-note">前端版本 {{appConfig.build.slice(0,7)}} · 中文优先 / English docs</view>
 </view>
</template>
