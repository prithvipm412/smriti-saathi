import {useEffect,useState} from 'react';
import {api} from './api';
let cached:Promise<'demo'|'home'|'unknown'>|undefined;
function read(){return cached??=api.get<{app_mode?:string;mode?:string}>('/health').then(h=>{const mode=h.app_mode||h.mode;return mode==='demo'||mode==='home'?mode:'unknown'}).catch(()=>{cached=undefined;return 'unknown' as const})}
export function useServerMode(){const [mode,setMode]=useState<'demo'|'home'|'unknown'>('unknown');useEffect(()=>{let alive=true;const refresh=()=>{cached=undefined;void read().then(m=>{if(alive)setMode(m)})};void read().then(m=>{if(alive)setMode(m)});window.addEventListener('smriti:connection',refresh);return()=>{alive=false;window.removeEventListener('smriti:connection',refresh)}},[]);return mode;}
