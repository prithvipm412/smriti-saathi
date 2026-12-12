import {useEffect} from 'react';
import {platform} from '../platform';
export default function ScreenReady(){
  useEffect(()=>{let second=0;const first=requestAnimationFrame(()=>{second=requestAnimationFrame(()=>{void platform.device.ready();void platform.voice.preload()})});return()=>{cancelAnimationFrame(first);cancelAnimationFrame(second)}},[]);
  return null;
}
