import NotificationRoute from './components/NotificationRoute';
import ScreenReady from './components/ScreenReady';
import PlatformStatus from './components/PlatformStatus';
import {useServerMode} from './lib/useServerMode';
import SetupGate from './components/SetupGate';
import {lazy,Suspense} from 'react';import {Link,Routes,Route} from 'react-router-dom';import {motion} from 'framer-motion';
const Setup=lazy(()=>import('./pages/Setup'));
const Elder=lazy(()=>import('./pages/Elder'));
const Game=lazy(()=>import('./pages/Game'));
const Caregiver=lazy(()=>import('./pages/Caregiver'));
const Report=lazy(()=>import('./pages/Report'));
const Consent=lazy(()=>import('./pages/Consent'));
const Demo=lazy(()=>import('./pages/Demo'));
function Landing(){const mode=useServerMode();return <main className="landing"><motion.div initial={{opacity:0,y:16}} animate={{opacity:1,y:0}} className="hero"><div className="eyebrow">A little care, every day</div><h1>Smriti Saathi</h1><p>A calm companion for Mummy, and a little more peace of mind for family.</p><div className="choices"><Link to="/elder" className="choice elder-choice"><span>01 · FOR SHANTI</span><strong>Elder companion</strong><small>Namaste, Mummy. Let’s talk.</small><b>→</b></Link><Link to="/caregiver" className="choice"><span>02 · FOR FAMILY</span><strong>Caregiver dashboard</strong><small>Today’s care, all in one place.</small><b>→</b></Link></div>{mode==='demo'&&<Link className="demolink" to="/demo">Explore demo controls ↗</Link>}</motion.div></main>}
function Loading(){return <main className="page loading-page" role="status">Loading Smriti Saathi…</main>}
export default function App(){return <Suspense fallback={<Loading/>}><SetupGate><Routes><Route path="/setup" element={<Setup/>}/><Route path="/" element={<Landing/>}/><Route path="/elder" element={<Elder/>}/><Route path="/elder/game" element={<Game/>}/><Route path="/caregiver/*" element={<Caregiver/>}/><Route path="/caregiver/report" element={<Report/>}/><Route path="/caregiver/consent" element={<Consent/>}/><Route path="/demo" element={<Demo/>}/></Routes><NotificationRoute/><ScreenReady/><PlatformStatus/></SetupGate></Suspense>}
