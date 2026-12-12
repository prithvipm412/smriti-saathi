import {useEffect,useState,type ReactNode} from 'react';
import {Navigate,useLocation} from 'react-router-dom';
import {connection} from '../lib/connection';
import {platform} from '../platform';
import {api} from '../lib/api';
export default function SetupGate({children}:{children:ReactNode}){
  const [,redraw]=useState(0);const [home,setHome]=useState(false);const location=useLocation();
  useEffect(()=>{const update=()=>redraw(x=>x+1);window.addEventListener('smriti:connection',update);void api.get<{app_mode?:string;mode?:string}>('/health').then(h=>setHome((h.app_mode||h.mode)==='home')).catch(()=>{});return()=>window.removeEventListener('smriti:connection',update)},[]);
  if(location.pathname==='/setup')return <>{children}</>;
  const c=connection();
  if((platform.native||home)&&(!c.onboarded||!c.deviceToken))return <Navigate to="/setup" replace/>;
  if(platform.native&&location.pathname==='/')return <Navigate to={c.role==='elder'?'/elder':'/caregiver'} replace/>;
  return <>{children}</>;
}
