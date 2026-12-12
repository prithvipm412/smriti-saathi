import {useEffect,useState} from 'react';
import {api} from '../lib/api';
import {connectStream} from '../lib/sse';
type Summary={date:string;generated_at:string|null;text_en:string;text_hi:string;doses_on_time:number;doses_total:number;checkins_done:number;checkins_total:number;open_alerts:number};
export default function DailySummary(){
  const [summary,setSummary]=useState<Summary>();
  useEffect(()=>{let alive=true;const refresh=()=>{void api.get<Summary>('/summary/today').then(s=>{if(alive&&typeof s.text_en==='string')setSummary(s)}).catch(()=>{})};refresh();const off=connectStream('caregiver',e=>{if(e.event==='daily_summary')refresh()});return()=>{alive=false;off()}},[]);
  if(!summary)return null;
  return <section className="panel daily-summary" aria-label="Daily family summary"><span className="eyebrow">DAILY FAMILY SUMMARY · {summary.date}</span><h2>Today, together</h2><p>{summary.text_en}</p><p lang="hi">{summary.text_hi}</p><small>{summary.generated_at?`Updated ${new Date(summary.generated_at).toLocaleTimeString('en-IN',{hour:'2-digit',minute:'2-digit',timeZone:'Asia/Kolkata'})} IST`:'Evening summary arrives at 8 PM IST.'}</small></section>;
}
