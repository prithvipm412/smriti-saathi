import {loadConnection} from './lib/connection';
import {initializePlatform} from './platform';
import {startRuntime} from './platform/runtime';
import React from 'react'; import ReactDOM from 'react-dom/client'; import {BrowserRouter} from 'react-router-dom'; import App from './App'; import './styles.css';
async function start(){await initializePlatform();await loadConnection();await startRuntime();ReactDOM.createRoot(document.getElementById('root')!).render(<React.StrictMode><BrowserRouter><App/></BrowserRouter></React.StrictMode>);

}
void start();
