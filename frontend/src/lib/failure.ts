import {useSyncExternalStore} from 'react';
let failure='';const listeners=new Set<()=>void>();
export function reportFailure(message:string){failure=message;listeners.forEach(f=>f())}
export function useFailure(){return useSyncExternalStore(cb=>{listeners.add(cb);return()=>{listeners.delete(cb)}},()=>failure)}
