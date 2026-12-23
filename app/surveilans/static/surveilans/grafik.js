/* Shared weekly charts for SINYAL. All dates are ISO Mondays in UTC. */
window.SinyalCharts = (() => {
  'use strict';
  const english = document.documentElement.lang === 'en';
  const locale = english ? 'en-GB' : 'id-ID';
  const tr = (id, en) => english ? en : id;
  const forecastLabel = tr('Prakiraan ', 'Forecast ');
  const forecastColors = {ili:'#16933b', sari:'#f56a00'};
  const WEEK = 7 * 86400000;
  const blue = '#187b58', red = '#c35d28', teal = '#008d83', ink = '#2a3438';
  const iso = t => new Date(t).toISOString().slice(0, 10);
  const shift = (date, weeks) => iso(Date.parse(date) + weeks * WEEK);
  const shortDate = new Intl.DateTimeFormat(locale, {day:'numeric', month:'short', year:'2-digit', timeZone:'UTC'});
  const number = new Intl.NumberFormat(locale, {maximumFractionDigits: 2});
  const esc = echarts.format.encodeHTML;
  const active = new Map();

  function element(tag, cls, parent, text) {
    const el = document.createElement(tag);
    el.className = cls;
    if (text != null) el.textContent = text;
    if (parent) parent.append(el);
    return el;
  }
  function button(parent, text, action) {
    const btn = element('button', '', parent, text);
    btn.type = 'button';
    btn.addEventListener('click', action);
    return btn;
  }
  function clear(id) {
    const entry = active.get(id);
    if (!entry) return;
    entry.observer.disconnect();
    entry.chart?.dispose();
    entry.root.replaceChildren();
    active.delete(id);
  }

  // Missing observations stay null, including weeks absent from the source.
  function series(name, color, x, y, extra = {}) {
    return {name, color, values:new Map(x.map((date,i) => [date,y[i]])), ...extra};
  }
  function bounds(s, f) {
    s.intervals = new Map(f.x.map((date,i) => [date, {
      low:f.b80[i], high:f.a80[i], innerLow:f.b50?.[i], innerHigh:f.a50?.[i],
      horizon:f.horizon?.[i], isolated:f.horizon && f.horizon[i-1] !== f.horizon[i]-1 && f.horizon[i+1] !== f.horizon[i]+1
    }]));
    return s;
  }
  function forecast(data, f, key) {
    if (!f?.x.length) return [];
    const s = bounds(series(forecastLabel+key.toUpperCase(),forecastColors[key],f.x,f.median,{dash:'dashed',width:2.8}), f);
    const last = data[key][data.x.indexOf(f.asal)];
    if (f.horizon[0] === 1 && last != null && !s.intervals.get(f.x[0]).isolated) {
      s.anchor = [f.asal, last];
    }
    return [s];
  }

  // Hide the baseline of each stack. Only the difference between bounds is filled.
  function bands(s, dates, base) {
    const output = [];
    for (const inner of [false, true]) {
      const low = [], width = [];
      for (const d of dates) {
        const b = s.intervals.get(d);
        const l = inner ? b?.innerLow : b?.low, h = inner ? b?.innerHigh : b?.high;
        const valid = !b?.isolated && l != null && h != null;
        low.push(valid ? l : null);
        width.push(valid ? h-l : null);
      }
      if (!low.some(n => n != null)) continue;
      const area = {...base, type:'line', stack:s.name + (inner ? '-50' : '-80'), stackStrategy:'all',
        silent:true, tooltip:{show:false}, showSymbol:false, lineStyle:{opacity:0}, emphasis:{disabled:true}, z:1};
      output.push({...area,data:low}, {...area,data:width,areaStyle:{color:s.color,opacity:inner ? .19 : .11}});
    }
    // Standalone horizons are diamonds with 80% whiskers, never joined across a gap.
    const isolated = [];
    dates.forEach((d,i) => {
      const b = s.intervals.get(d);
      if (b?.isolated) isolated.push([i,s.values.get(d),b.low,b.high,b.horizon]);
    });
    if (isolated.length) output.push({...base, type:'custom', z:6, data:isolated,
      encode:{x:0,y:[1,2,3]}, renderItem(params, api) {
        const [x,y] = api.coord([api.value(0),api.value(1)]);
        const lo = api.coord([api.value(0),api.value(2)])[1], hi = api.coord([api.value(0),api.value(3)])[1];
        const line = (x1,y1,x2,y2) => ({type:'line',shape:{x1,y1,x2,y2},style:{stroke:s.color,lineWidth:1.6}});
        return {type:'group',children:[
          line(x,lo,x,hi), line(x-5,lo,x+5,lo), line(x-5,hi,x+5,hi),
          {type:'polygon',shape:{points:[[x,y-6],[x+6,y],[x,y+6],[x-6,y]]},style:{fill:s.color,stroke:'#fff'}},
          {type:'text',style:{x,y:hi-7,text:'+'+api.value(4)+(params.coordSys.width<500?'':tr(' mgg', ' wk')),align:x>params.coordSys.x+params.coordSys.width-24?'right':'center',verticalAlign:'bottom',font:'bold 11px Segoe UI',fill:s.color}}
        ]};
      }
    });
    return output;
  }

  function plotSeries(s, dates, grid) {
    const base = {name:s.name, color:s.color, xAxisIndex:grid, yAxisIndex:s.right ? 1 : grid};
    const data = dates.map(d => {
      if (s.anchor?.[0] === d) return s.anchor[1];
      if (s.intervals?.get(d)?.isolated) return null;
      const v = s.values.get(d);
      return v != null && s.colors ? {value:v,itemStyle:{color:s.colors[v]}} : v ?? null;
    });
    const main = {...base, type:s.type || 'line', data, showSymbol:!!s.points, symbol:'circle',
      symbolSize:s.type === 'scatter' ? 8 : 4, connectNulls:false, stack:s.stack,
      barMaxWidth:22, lineStyle:{width:s.width || 2.3,type:s.dash || 'solid'},
      areaStyle:s.fill?{color:new echarts.graphic.LinearGradient(0,0,0,1,[
        {offset:0,color:s.color+'22'},{offset:1,color:s.color+'00'}
      ])}:undefined,
      itemStyle:{color:s.color,borderRadius:[2,2,0,0]}, emphasis:{focus:'series'}, z:3};
    return s.intervals ? [...bands(s,dates,base),main] : [main];
  }

  function tooltip(date, items) {
    const rows = [];
    for (const s of items) {
      const value = s.values.get(date);
      if (value == null) continue;
      const b = s.intervals?.get(date);
      let detail = '';
      if (b) {
        detail = (b.horizon ? '+'+b.horizon+tr(' mgg · ', ' wk · ') : '') + '80%: '+number.format(b.low)+'–'+number.format(b.high);
        if (b.innerLow != null) detail += ' · 50%: '+number.format(b.innerLow)+'–'+number.format(b.innerHigh);
      }
      if (s.lag) detail += ' · Data '+shift(date,-s.lag);
      if (s.power?.has(date)) detail += ' · '+number.format(s.power.get(date))+' MW';
      rows.push('<div class="ec-row"><i style="background:'+s.color+'"></i><span>'+esc(s.name)+'</span><b>'+
        number.format(value)+(s.right?'%':'')+'</b></div>'+(detail?'<small>'+esc(detail)+'</small>':''));
    }
    return '<b>'+esc(shortDate.format(Date.parse(date)))+'</b>'+(rows.join('') || tr('<br>Data tidak tersedia', '<br>No data available'));
  }

  function option(cfg, dates, selected, range, narrow) {
    const panels = cfg.panels || [{title:tr('Kasus / minggu', 'Cases / week'),height:275}];
    const grid=[], xAxis=[], yAxis=[], plots=[], title=[];
    let top = 0;
    const left = narrow ? 41 : 56, right = cfg.dual ? (narrow ? 42 : 54) : 26;
    const axisStyle = {fontFamily:'Segoe UI, Arial, sans-serif',fontSize:11,color:'#697176'};
    const compact = new Intl.NumberFormat(locale,{notation:'compact',maximumFractionDigits:1});
    const heading = {fontFamily:'Segoe UI, Arial, sans-serif',fontWeight:600,fontSize:12,color:'#495054'};
    panels.forEach((panel,i) => {
      const items = cfg.items.filter(s => s.panel === panel.key);
      title.push({text:panel.title,top,left:0,textStyle:heading});
      if (cfg.dual) title.push({text:tr('Positif (%)', 'Positive (%)'),right:0,top,textStyle:{...heading,color:teal}});
      top += 37;
      grid.push({left,right,top,height:panel.height,outerBoundsMode:'none'});
      top += panel.height+16;
      xAxis.push({gridIndex:i,type:'category',data:dates,axisTick:{show:false},
        axisLine:{lineStyle:{color:'#d5e0ed'}},axisLabel:{...axisStyle,show:i===panels.length-1,
          hideOverlap:true,margin:12,formatter:d=>shortDate.format(Date.parse(d))},
        axisPointer:{snap:true,label:{show:false},lineStyle:{color:'#8aa3c2',type:'dashed'}}});
      const y = {gridIndex:i,type:'value',scale:panel.key==='y5',splitNumber:cfg.panels?3:5,
        axisLabel:{...axisStyle,formatter:n=>narrow&&Math.abs(n)>=1000?compact.format(n):number.format(n)},splitLine:{lineStyle:{color:'#e9eff7',type:'dashed'}}};
      if (panel.key==='y3' && !items.some(s=>s.values.size) && !cfg.windows.length)
        title.push({text:tr('Tidak ada laporan', 'No reports'),top:top-panel.height/2-30,left:'center',textStyle:axisStyle});
      if (panel.key==='y6') Object.assign(y,{min:0,max:3,interval:1});
      if (['y','y3','y7'].includes(panel.key)) y.minInterval=1;
      yAxis.push(y);
      if (cfg.dual) yAxis.push({...y,position:'right',min:0,splitLine:{show:false},axisLabel:{...axisStyle,color:teal,formatter:'{value}%'}});
      for (const s of items) plots.push(...plotSeries(s,dates,i));
      if (cfg.panels) {
        const annotations = {type:'line',silent:true,xAxisIndex:i,yAxisIndex:i,data:[],symbol:'none'};
        if (cfg.focus) annotations.markLine = {symbol:'none',label:{show:false},lineStyle:{color:ink,type:'dotted'},data:[{xAxis:cfg.focus}]};
        if (panel.key==='y3') {
          const locate = d => dates.findIndex(day=>day>=d);
          annotations.markArea = {silent:true,data:cfg.windows.filter(j=>j.x1>dates[0]&&j.x0<=dates.at(-1)).map(j=>[
            {xAxis:Math.max(0,locate(j.x0)),name:j.teks,label:{show:j.relevan,position:'insideTopLeft',fontSize:10,color:'#602689'},
              itemStyle:{color:j.relevan?'#9851cb36':'#8796aa22'}},
            {xAxis:locate(j.x1)<0?dates.length-1:locate(j.x1)}
          ])};
        }
        plots.push(annotations);
      }
    });
    const axes = grid.map((_,i)=>i);
    const zoom = {xAxisIndex:axes,startValue:range[0],endValue:range[1],filterMode:'filter',minValueSpan:Math.min(2,dates.length-1)};
    return {animation:false,textStyle:{fontFamily:'Segoe UI, Arial, sans-serif'},aria:{enabled:true,label:{description:cfg.title}},
      grid,xAxis,yAxis,title,series:plots,legend:{show:false,data:cfg.items.map(s=>s.name),selected},
      axisPointer:{link:[{xAxisIndex:'all'}]},
      tooltip:{trigger:'axis',confine:true,className:'ec-tooltip',borderColor:'#dbe6f3',
        textStyle:{color:ink,fontSize:13},formatter:params=>params.length?tooltip(params[0].axisValue,cfg.items.filter(s=>selected[s.name]!==false)):''},
      dataZoom:[{...zoom,type:'inside',zoomOnMouseWheel:'ctrl',moveOnMouseMove:false,preventDefaultMouseMove:false},
        {...zoom,type:'slider',bottom:8,height:22,left,right,showDetail:false,brushSelect:false,borderColor:'#dce7f5',
         fillerColor:'#2872ee1f',backgroundColor:'#f6f9fe',handleStyle:{color:'#fff',borderColor:blue},moveHandleSize:0}]};
  }
  function download(blob, filename) {
    const a = document.createElement('a');
    a.download = filename;
    a.href = URL.createObjectURL(blob);
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),30000);
  }

  function exportChart(state, type) {
    const {chart, cfg, dates, range, selected, root} = state;
    if (!chart) return;
    const filename = 'SINYAL-'+root.id+'-'+dates[range[0]]+'-'+dates[range[1]];
    const items = cfg.items.filter(s=>selected[s.name]!==false);
    if (type === 'CSV') {
      const rows = [['tanggal_tampil','tanggal_data','seri','nilai','bawah_80','atas_80','bawah_50','atas_50','daya_api_MW']];
      for (const d of dates.slice(range[0],range[1]+1)) {
        for (const s of items) {
          const b=s.intervals?.get(d);
          if (!s.values.has(d)) continue;
          const name = /^[\s=+@-]/.test(s.name) ? "'"+s.name : s.name;
          rows.push([d,shift(d,-(s.lag||0)),name,s.values.get(d),b?.low,b?.high,b?.innerLow,b?.innerHigh,s.power?.get(d)]);
        }
      }
      const csv = rows.map(row=>row.map(v=>'"'+String(v??'').replaceAll('"','""')+'"').join(',')).join('\r\n');
      return download(new Blob(['\ufeff',csv],{type:'text/csv;charset=utf-8'}),filename+'.csv');
    }
    const svg = new DOMParser().parseFromString(chart.renderToSVGString(),'image/svg+xml').documentElement;
    const width = chart.getWidth(), height = chart.getHeight();
    const ns = 'http://www.w3.org/2000/svg';
    function add(tag, attrs, text) {
      const node = document.createElementNS(ns,tag);
      for (const [key,value] of Object.entries(attrs)) node.setAttribute(key,value);
      if (text) node.textContent = text;
      svg.append(node);
      return node;
    }
    const textStyle = {'font-size':13,'font-family':'Arial, sans-serif',fill:ink};
    let y=height+22;
    for (const name of [cfg.title,...items.map(s=>s.name)]) {
      const row=add('text',{...textStyle,x:22,y},name);
      if (name===cfg.title) row.setAttribute('font-weight','bold');
      else add('circle',{cx:10,cy:y-5,r:4,fill:items.find(s=>s.name===name).color});
      y+=21;
    }
    const w=Math.max(width,540,...items.map(s=>s.name.length*8+22));
    svg.setAttribute('height',y);
    svg.setAttribute('width',w);
    svg.setAttribute('viewBox','0 0 '+w+' '+y);
    svg.prepend(add('rect',{width:w,height:y,fill:'white'}));
    if (type==='Cetak / PDF') {
      const paper = element('div','ec-paper',document.body);
      paper.append(svg);
      window.print();
      paper.remove();
      return;
    }
    const blob=new Blob([new XMLSerializer().serializeToString(svg)],{type:'image/svg+xml'});
    if (type==='SVG') return download(blob,filename+'.svg');
    const img=new Image();
    img.onload=()=>{
      const canvas=document.createElement('canvas');
      canvas.width=w*2; canvas.height=y*2;
      canvas.getContext('2d').drawImage(img,0,0,canvas.width,canvas.height);
      URL.revokeObjectURL(img.src);
      canvas.toBlob(file=>download(file,filename+'.png'));
    };
    img.src=URL.createObjectURL(blob);
  }

  function mount(id,cfg) {
    const root=document.getElementById(id);
    if (!root) return;
    const previous=active.get(id);
    const selected=previous?.selected || {};
    const oldRange=previous?.range.map(i=>previous.dates[i]);
    clear(id);
    root.className='sinyal-chart';
    root.style.removeProperty('height');
    root.setAttribute('aria-label',cfg.title);
    const keys=cfg.items.flatMap(s=>[...s.values.keys()]).sort();
    if (!keys.length) {
      root.textContent=tr('Belum ada data untuk grafik ini.', 'No data for this chart yet.');
      return;
    }
    root.replaceChildren();
    const first=keys[0], last=keys.at(-1);
    const from=cfg.range?.[0] || first, to=cfg.range?.[1] || last;
    const dates=[];
    const start=Date.parse(first)-Math.max(0,Math.ceil((Date.parse(first)-Date.parse(from))/WEEK))*WEEK;
    for(let t=start;t<=Math.max(Date.parse(to),Date.parse(last));t+=WEEK) dates.push(iso(t));
    const index=d=>{const i=dates.findIndex(v=>v>=d);return i<0?dates.length-1:i;};
    const state={cfg,root,dates,selected,range:(oldRange||[from,to]).map(index)};
    active.set(id,state);
    const bar=element('div','ec-tools',root);
    const times=element('div','ec-times',bar);
    times.setAttribute('role','group');
    times.setAttribute('aria-label',tr('Rentang waktu', 'Time range'));
    const actions=element('div','ec-actions',bar);
    const legend=element('div','ec-key',root);
    const plot=element('div','ec-plot',root);
    plot.style.height=(cfg.panels ? cfg.panels.reduce((h,p)=>h+p.height+53,74) : 405)+'px';
    const controls=[];
    function highlight(preferred){
      // For exactly two years of history, "2 th" and "Semua" can cover the same weeks.
      const selectedButton=preferred || controls.findLast(({range})=>range.every((v,i)=>v===state.range[i]))?.btn;
      for(const {btn} of controls) btn.setAttribute('aria-pressed',String(btn===selectedButton));
    }
    const anchor=cfg.latest || last;
    for(const [name,months] of [[tr('1 bln', '1 mo'),1],[tr('3 bln', '3 mo'),3],[tr('6 bln', '6 mo'),6],[tr('1 th', '1 yr'),12],[tr('2 th', '2 yr'),24],[tr('Semua', 'All'),0]]) {
      const d=new Date(anchor);
      d.setUTCMonth(d.getUTCMonth()-months);
      if(months && iso(d)<shift(first,-2)) continue;
      const range=months?[index(iso(d)),index(months<6?shift(anchor,4):last)]:[0,dates.length-1];
      const btn=button(times,name,()=>{
        state.range=range;
        state.chart.dispatchAction({type:'dataZoom',startValue:range[0],endValue:range[1]});
        highlight(btn);
      });
      btn.title=dates[range[0]]+' – '+dates[range[1]];
      controls.push({btn,range});
    }
    highlight();
    const menu=element('select','',actions);
    menu.setAttribute('aria-label',tr('Unduh grafik atau data', 'Download chart or data'));
    menu.add(new Option(tr('Unduh', 'Download'),''));
    for(const kind of ['PNG','SVG','CSV','Cetak / PDF']) menu.add(new Option(kind==='Cetak / PDF' ? tr(kind,'Print / PDF') : kind,kind));
    menu.onchange=()=>{
      const type=menu.value;
      menu.value='';
      if(type) exportChart(state,type);
    };
    if (root.requestFullscreen && document.fullscreenEnabled) {
      const expand=button(actions,'⛶',()=>document.fullscreenElement?document.exitFullscreen():root.requestFullscreen());
      expand.setAttribute('aria-label',tr('Layar penuh', 'Full screen'));
      expand.title=tr('Layar penuh', 'Full screen');
    }
    for (const s of cfg.items) {
      if (!(s.name in selected)) selected[s.name]=!s.hidden;
      const btn=button(legend,s.name,()=>{
        selected[s.name]=!selected[s.name];
        btn.setAttribute('aria-pressed',String(selected[s.name]));
        state.chart.dispatchAction({type:selected[s.name]?'legendSelect':'legendUnSelect',name:s.name});
      });
      btn.style.setProperty('--series',s.color);
      btn.dataset.style=s.dash || s.type || 'solid';
      btn.setAttribute('aria-pressed',String(selected[s.name]));
    }
    function draw(){
      if(!plot.clientWidth || !plot.clientHeight) return;
      if(state.chart) return state.chart.resize();
      const chart=state.chart=echarts.init(plot,null,{renderer:'svg'});
      chart.setOption(option(cfg,dates,selected,state.range,plot.clientWidth<600));
      chart.on('datazoom',()=>{
        const z=chart.getOption().dataZoom[0];
        state.range=[z.startValue,z.endValue];
        highlight();
      });
    }
    state.observer=new ResizeObserver(draw);
    state.observer.observe(plot);
    draw();
  }

  function national(id,p,range,showForecast=true) {
    const dual=id==='grafik-nasional';
    const items=[series('ILI · FluID',blue,p.x,p.ili,{fill:true}),series('SARI · FluID',red,p.x,p.sari,{fill:true})];
    if(dual) items.push(series(tr('Positivitas · FluNet', 'Positivity · FluNet'),teal,p.x,p.flu_pos,{right:true,dash:'dotted',width:2}));
    if(showForecast) items.push(...forecast(p,p.prakiraan_ili,'ili'), ...forecast(p,p.prakiraan,'sari'));
    const latest=p.x.at(-1);
    const end=showForecast?[latest,...(p.prakiraan_ili?.x||[]),...(p.prakiraan?.x||[])].sort().at(-1):latest;
    const start=range?.[0] || p.x[dual?0:Math.max(0,p.x.length-78)];
    const until=range?.[1] && range[1]>end ? range[1] : end;
    mount(id,{title:tr('Indonesia · ILI dan SARI', 'Indonesia · ILI and SARI')+(dual?tr(' dan positivitas influenza', ' and influenza positivity'):tr(' · Prakiraan', ' · Forecast')),items,dual,latest,range:[start,until]});
  }
  function hindcast(d) {
    clear('grafik-uji');
    const color = d.sasaran.startsWith('SARI') ? forecastColors.sari : forecastColors.ili;
    const items=[series(tr('Yang terjadi', 'Observed'),ink,d.x,d.y),
      bounds(series(forecastLabel+d.h+tr(' minggu sebelumnya · 80%', ' weeks ahead · 80%'),color,d.x,d.median,{dash:'dashed'}),d)];
    mount('grafik-uji',{title:tr(d.sasaran,d.sasaran.split(' ')[0]+' · WHO FluID')+tr(' · Uji retrospektif', ' · Retrospective test'),items,range:[d.x[Math.max(0,d.x.length-104)],d.x.at(-1)]});
  }
  function province(t,range) {
    const settings={skdr_ili:['ILI',blue],skdr_pneumonia:['Pneumonia',red],skdr_ispa:['ISPA',teal]};
    const items=Object.entries(t.seri).map(([key,y])=>series(settings[key][0]+' · SKDR',settings[key][1],t.x,y,
      {points:true,hidden:key==='skdr_ispa'}));
    for(const [key,label,color] of [['skdr_ili','ILI',forecastColors.ili],['skdr_pneumonia','Pneumonia',forecastColors.sari]]){
      const f=t.prakiraan?.[key];
      if(f?.x?.length) items.push(bounds(series(forecastLabel+label,color,f.x,f.median,{dash:'dashed',width:2.8}),f));
    }
    mount('grafik-prov',{title:'SKDR · '+t.nama,items,range});
  }
  return {national,hindcast,province,mount,clear,series,shift};
})();
