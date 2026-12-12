import {Component,type ReactNode} from 'react';
import {platform} from '../platform';
export default class AppErrorBoundary extends Component<{children:ReactNode},{failed:boolean}>{
  state={failed:false};
  static getDerivedStateFromError(){return {failed:true}}
  componentDidCatch(){requestAnimationFrame(()=>{void platform.device.ready()})}
  render(){return this.state.failed?<main className="setup-page" role="alert"><h1>Let’s try again</h1><p>Something could not load. कृपया फिर से कोशिश करें।</p><button onClick={()=>window.location.reload()}>Retry / फिर कोशिश करें</button></main>:this.props.children}
}
