import type {StreamEvent} from './sse';
type Listener=(event:StreamEvent)=>void;const listeners=new Set<Listener>();export const mockEvents={subscribe(listener:Listener){listeners.add(listener);return()=>listeners.delete(listener)},emit(event:StreamEvent){listeners.forEach(listener=>listener(event))}};
