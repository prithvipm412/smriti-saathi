import AppErrorBoundary from './components/AppErrorBoundary';
import {platform} from './platform';
import {MotionConfig} from 'framer-motion';
import {loadConnection} from './lib/connection';
import {initializePlatform} from './platform';
import {startRuntime} from './platform/runtime';
import React from 'react'; import ReactDOM from 'react-dom/client'; import {BrowserRouter} from 'react-router-dom'; import App from './App'; import './styles.css';
async function start(){await initializePlatform();await loadConnection();await startRuntime();ReactDOM.createRoot(document.getElementById('root')!).render(<React.StrictMode><AppErrorBoundary><MotionConfig reducedMotion="user"><BrowserRouter><App/></BrowserRouter></MotionConfig></AppErrorBoundary></React.StrictMode>);

}
void start().catch(()=>{const root=document.getElementById('root')!;root.textContent='Could not start Smriti Saathi. Please close and reopen the app. कृपया ऐप फिर खोलें।';const retry=document.createElement('button');retry.textContent='Retry / फिर कोशिश करें';retry.onclick=()=>window.location.reload();root.appendChild(retry);requestAnimationFrame(()=>{void platform.device.ready()})});
