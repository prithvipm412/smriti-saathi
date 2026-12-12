import {useEffect,useState} from 'react';
import {platform} from './index';
export function AudioPlayer({src}:{src:string}){
  const [playing,setPlaying]=useState(false);
  const [error,setError]=useState('');
  useEffect(()=>()=>{void platform.voice.stopAll()},[src]);
  async function toggle(){if(playing){await platform.voice.stopAll();setPlaying(false);return;}setPlaying(true);setError('');try{await platform.voice.playUrl(src)}catch{setError('Could not play message.')}finally{setPlaying(false)}}
  return <div><button onClick={()=>void toggle()} aria-label={playing?'Stop message':'Play message'}>{playing?'Stop':'Play message'}</button>{error&&<span role="alert">{error}</span>}</div>;
}
