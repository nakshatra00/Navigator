<script setup>
import { computed, ref, watch } from 'vue'
import { api } from '../api.js'
import Icon from '../components/Icon.vue'
import Modal from '../components/Modal.vue'
import DataHead from '../components/DataHead.vue'
import { useMenus } from '../menus.js'
import { fileName, saveExcel } from '../xlsx.js'
const props=defineProps({bootstrap:Object})
const emit=defineEmits(['changed','notify'])
// Opens on the category with the most peer sets.
function mostUsed(){const sets=id=>props.bootstrap.subcategories.reduce((n,s)=>n+(s.category_id===id?s.peer_count:0),0);return [...props.bootstrap.categories].sort((a,b)=>sets(b.id)-sets(a.id))[0]?.id}
const selectedId=ref(mostUsed()), search=ref(''), showArchived=ref(false), origin=ref('all'), modal=ref(null), form=ref({}), error=ref(''), saving=ref(false)
const selected=computed(()=>props.bootstrap.categories.find(c=>c.id===selectedId.value))
const categories=computed(()=>props.bootstrap.categories.filter(c=>(showArchived.value||!c.archived)&&(origin.value==='all'||origin.value===c.origin)&&(c.name.toLowerCase().includes(search.value.toLowerCase())||props.bootstrap.subcategories.some(s=>s.category_id===c.id&&s.name.toLowerCase().includes(search.value.toLowerCase())))))
const subs=computed(()=>props.bootstrap.subcategories.filter(s=>s.category_id===selectedId.value&&(showArchived.value||!s.archived)))
const customParents=computed(()=>props.bootstrap.categories.filter(c=>c.origin==='custom'&&!c.archived))
watch(categories,()=>{if(!categories.value.some(c=>c.id===selectedId.value))selectedId.value=categories.value[0]?.id})
function open(kind,item={}){modal.value=kind;error.value='';form.value={id:item.id,name:item.name||'',category_id:item.category_id||selectedId.value,resource:kind.includes('category')?'categories':'subcategories',...item}}
async function save(){
  saving.value=true;error.value=''
  try{
    const kind=modal.value, isCategory=kind==='category'||kind==='edit-category', endpoint=isCategory?'categories':'subcategories'
    let result
    if(kind==='archive')result=await api(`/${form.value.resource}/${form.value.id}`,{method:'DELETE',body:{}})
    else result=await api(`/${endpoint}${form.value.id?'/'+form.value.id:''}`,{method:form.value.id?'PATCH':'POST',body:{name:form.value.name,...(!isCategory?{category_id:Number(form.value.category_id)}:{})}})
    if(kind==='category'){selectedId.value=result.id;origin.value='all';search.value=''}
    if(kind==='archive')showArchived.value=true
    modal.value=null;emit('changed');emit('notify',kind==='archive'?'Archived. Existing history is preserved.':'Classification saved.')
  }catch(e){error.value=e.message}finally{saving.value=false}
}
const root=ref(null),closeMenus=useMenus(root)
async function exportList(){try{await saveExcel([{name:'Subcategories',rows:[['Category','Subcategory','Funds','Peer sets','Status'],...subs.value.map(s=>[selected.value.name,s.name,s.fund_count,s.peer_count,s.archived||selected.value.archived?'Archived':'Active'])],filter:true}],fileName('Classifications',selected.value.name))}catch(e){error.value=e.message}}
async function restore(resource,item){try{await api(`/${resource}/${item.id}`,{method:'PATCH',body:{archived:false}});emit('changed');emit('notify','Classification restored.')}catch(e){error.value=e.message}}
</script>
<template>
  <div ref="root">
  <DataHead page="taxonomy"><button class="button primary" @click="open('category')"><Icon name="plus" :size="18" />New category</button></DataHead>
  <div class="error-banner" v-if="error&&!modal" role="alert">{{ error }}</div>
  <div class="two-pane"><aside class="sheet-card pick-list" aria-label="Categories">
      <div class="pick-tools"><input v-model="search" placeholder="Find a category" type="search" aria-label="Search classifications" /><details class="menu"><summary :class="{on:origin!=='all'||showArchived}">Filter</summary><div><label class="field">Show<select v-model="origin"><option value="all">All categories</option><option value="official">AMFI categories</option><option value="custom">Your own categories</option></select></label><label class="tick"><input v-model="showArchived" type="checkbox" />Include archived</label></div></details></div>
      <button v-for="c in categories" :key="c.id" type="button" class="pick-item" :aria-pressed="selectedId===c.id" @click="selectedId=c.id"><span>{{ c.name }}<em v-if="c.origin==='custom'"> · Yours</em><em v-if="c.archived"> · Archived</em></span><small>{{ c.subcategory_count }}</small></button>
      <p v-if="!categories.length" class="nothing">No category matches.</p></aside>
    <section v-if="selected" class="sheet-card">
      <div class="card-head"><div><h2>{{ selected.name }}</h2><p>{{ selected.origin==='official'?'From AMFI, so it cannot be edited. Use New category to make your own.':'Your own category' }}</p></div><div class="card-actions">
        <button class="button secondary" :disabled="!subs.length" @click="exportList">Export to Excel</button>
        <template v-if="selected.origin==='custom'"><button v-if="selected.archived" class="button secondary" @click="restore('categories',selected)">Restore</button><template v-else><details class="menu"><summary>More</summary><div class="menu-list"><button type="button" @click="closeMenus();open('edit-category',selected)"><b>Rename</b></button><button type="button" @click="closeMenus();open('archive',{...selected,resource:'categories'})"><b>Archive</b><small>You can restore it later</small></button></div></details><button class="button primary" @click="open('subcategory')"><Icon name="plus" :size="16" />Add subcategory</button></template></template></div></div>
      <div class="grid-scroll gap"><table class="grid"><thead><tr><th>Subcategory</th><th class="n">Funds</th><th class="n">Peer sets</th><th v-if="selected.origin==='custom'"><span class="sr-only">Change</span></th></tr></thead><tbody>
        <tr v-for="s in subs" :key="s.id"><td>{{ s.name }}<small v-if="s.archived"> · Archived</small></td><td class="n">{{ s.fund_count.toLocaleString('en-IN') }}</td><td class="n">{{ s.peer_count||'—' }}</td><td v-if="selected.origin==='custom'" class="n"><button v-if="s.archived" class="row-action" :disabled="!!selected.archived" @click="restore('subcategories',s)">Restore</button><template v-else><button class="row-action" :disabled="!!selected.archived" @click="open('edit-subcategory',s)">Edit</button><button class="row-action" @click="open('archive',{...s,resource:'subcategories'})">Archive</button></template></td></tr>
        <tr v-if="!subs.length"><td colspan="4" class="nothing">No subcategories yet.</td></tr></tbody></table></div>
      <p class="line-note">To put a fund in one of your own subcategories, open the fund from the Fund library.</p>
    </section><section v-else class="sheet-card nothing"><p>No category to show.</p></section></div>
  <Modal v-if="modal" :title="({category:'Create custom category','edit-category':'Edit custom category',subcategory:'Create custom subcategory','edit-subcategory':'Edit custom subcategory',archive:'Archive classification?'})[modal]" @close="!saving&&(modal=null)"><form class="modal-form" @submit.prevent="save"><div class="error-banner" v-if="error" role="alert">{{ error }}</div><template v-if="modal==='archive'"><p>Archive <strong>{{ form.name }}</strong>? Its saved records remain available. Peer sets below an archived classification leave the active view until the classification is restored.</p></template><template v-else><label class="field">Name<input v-model="form.name" required maxlength="200" placeholder="e.g. Investment research" autofocus /></label><label v-if="modal.includes('subcategory')" class="field">Custom parent category<select v-model="form.category_id" required><option v-for="c in customParents" :key="c.id" :value="c.id">{{ c.name }}</option></select></label><div class="soft-notice">This is a custom research classification. Official source labels stay intact.</div></template><div class="modal-actions"><button type="button" class="button secondary" :disabled="saving" @click="modal=null">Cancel</button><button class="button primary" :disabled="saving">{{ saving?'Saving…':modal==='archive'?'Archive':'Save classification' }}</button></div></form></Modal>
  </div>
</template>
<style scoped>.gap { margin-top:12px }</style>
