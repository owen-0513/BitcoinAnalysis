<template>
  <main class="market">
    <small>MARKET LAB / USD</small>
    <h1>加密貨幣分析</h1>
    <div class="switches">
      <button v-for="(label,i) in labels" :key="label" :aria-pressed="tab===i" @click="choose(i)">{{ label }}</button>
    </div>
    <section aria-live="polite">
      <header><h2>{{ labels[tab] }}</h2><button :disabled="pending[key]" @click="load(key)">重新載入</button></header>
      <p v-if="pending[key]" role="status">正在連線，休眠中的服務可能需要約一分鐘啟動。</p>
      <p v-if="errors[key]" class="warning">{{ errors[key] }} {{ row ? '保留上次讀取的資料。' : '請稍後再試。' }}</p>
      <template v-if="row">
        <p :class="{warning: stale}">{{ stale ? '歷史快取，非即時行情' : 'CoinGecko 資料快照' }} · {{ stamp }}</p>
        <strong>{{ usd(row.current_price) }}</strong>
        <p>{{ tab < 2 ? '資料時間的美元價格' : '模型輸入的最後一筆價格' }}</p>
        <dl v-if="tab < 2"><div><dt>市值</dt><dd>{{ usd(row.market_cap) }}</dd></div><div><dt>24 小時交易量</dt><dd>{{ usd(row.total_volume) }}</dd></div></dl>
        <template v-else>
          <dl><div><dt>隨機森林模型估計值</dt><dd>{{ usd(row.predicted_price) }}</dd></div></dl>
          <details v-if="row.recommendations"><summary>查看原始模型策略輸出</summary>
            <dl><div v-for="(value,label) in row.recommendations" :key="label"><dt>{{ label }}</dt><dd>{{ typeof value === 'number' ? usd(value) : value }}</dd></div></dl>
          </details>
          <p>僅供模型實驗展示。結果依據上述歷史資料計算，未驗證預測準確率。</p>
        </template>
      </template>
    </section>
  </main>
</template>
<script>
import axios from 'axios';
const origin = process.env.VUE_APP_API_URL || 'https://bitcoinanalysis.onrender.com';
export default {
  name: 'BitcoinData',
  data() {
    return { tab: 0, labels: ['比特幣資料','以太幣資料','比特幣預測','以太幣預測'],
      pending: {}, errors: {}, values: {} };
  },
  computed: {
    key() { return ['cryptocurrency','cryptocurrency','predict','predict_eth'][this.tab]; },
    row() {
      const data = this.values[this.key];
      if (this.tab >= 2) return data;
      return data && data.find(item => item.id === (this.tab ? 'ethereum' : 'bitcoin'));
    },
    stamp() {
      const time = Date.parse(this.row.as_of);
      return Number.isFinite(time) ? new Date(time).toLocaleString('zh-TW') : '來源未提供時間';
    },
    stale() {
      const age = Date.now() - Date.parse(this.row.as_of);
      return this.errors[this.key] || this.row.cached !== false || !Number.isFinite(age) || age < 0 || age > 900000;
    }
  },
  mounted() { this.load(this.key); },
  methods: {
    choose(i) { this.tab = i; if (!this.values[this.key] || this.errors[this.key]) this.load(this.key); },
    usd(n) { return Number.isFinite(n) ? n.toLocaleString('en-US',{style:'currency',currency:'USD'}) : '—'; },
    async load(key) {
      if (this.pending[key]) return;
      this.pending[key] = true;
      try {
        const { data } = await axios.get(origin + '/' + key, { timeout: 75000 });
        const valid = key === 'cryptocurrency'
          ? Array.isArray(data) && ['bitcoin','ethereum'].every(id => data.some(x => x.id === id && Number.isFinite(x.current_price)))
          : data && Number.isFinite(data.predicted_price) && Number.isFinite(data.current_price);
        if (!valid) throw new Error('Invalid data');
        this.values[key] = data;
        this.errors[key] = '';
      } catch (e) {
        this.errors[key] = e.code === 'ECONNABORTED' ? '連線逾時。' : '暫時無法取得完整資料。';
      } finally { this.pending[key] = false; }
    }
  }
};
</script>
<style scoped>
.market{max-width:900px;margin:48px auto;padding:0 5%;color:#172840;line-height:1.65;text-align:left}
small{color:#2454bf;letter-spacing:2px;font-weight:bold}h1{margin:6px 0 22px}h2{font-size:21px;margin:0}
.switches,dl{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
button{font:inherit;font-weight:600;padding:10px;border:1px solid #cad6e6;background:white;color:#204698;border-radius:9px;cursor:pointer}
button[aria-pressed=true]{background:#1949b6;color:white}button:disabled{opacity:.5;cursor:wait}
section{margin:18px 0;border:1px solid #dae1ec;border-radius:16px;background:white;padding:clamp(15px,4vw,36px)}
header{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap}header button{font-size:14px}
strong{font-size:clamp(26px,6vw,50px);letter-spacing:-1px}p,dt{color:#51647c;font-size:15px}.warning{background:#fff3da;color:#754600;padding:10px;border-radius:6px}
dl div{background:#eff4fb;padding:15px;border-radius:10px}dd{margin:5px 0 0;font-weight:700;overflow-wrap:anywhere}summary{cursor:pointer;color:#1949b6}
@media(min-width:680px){.switches{grid-template-columns:repeat(4,1fr)}}@media(max-width:620px){dl{grid-template-columns:1fr}}
</style>
