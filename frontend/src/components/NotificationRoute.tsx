import {useEffect} from 'react';
import {useNavigate} from 'react-router-dom';
import {storage} from '../platform/storage';
export default function NotificationRoute(){const navigate=useNavigate();useEffect(()=>{const open=()=>navigate('/elder');window.addEventListener('smriti:open-reminder',open);void storage.get('notification-open').then(value=>{if(value)open()});return()=>window.removeEventListener('smriti:open-reminder',open)},[navigate]);return null}
