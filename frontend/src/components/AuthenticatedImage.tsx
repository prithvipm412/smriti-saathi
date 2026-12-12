import {useEffect,useState} from 'react';
import {mediaBlob} from '../lib/connection';
export default function AuthenticatedImage({src,alt}:{src:string;alt:string}){const [url,setUrl]=useState('');useEffect(()=>{let alive=true,objectUrl='';void mediaBlob(src).then(blob=>{if(alive){objectUrl=URL.createObjectURL(blob);setUrl(objectUrl)}}).catch(()=>{});return()=>{alive=false;if(objectUrl)URL.revokeObjectURL(objectUrl)}},[src]);return url?<img src={url} alt={alt}/>:<p>{alt}</p>}
