export type Alternative = {text: string; confidence: number};
export type ScheduleItem = {id: string; kind: 'dose'|'checkin'; ref_id: number; title: string; scheduled_at: string; voice_url?:string|null; voice_version?:string|null};
export type Schedule = {schedule_version: number; virtual_now: string; household_tz: string; items: ScheduleItem[]};
export type PermissionStatus = {microphone: boolean; notifications: boolean; exactAlarms: boolean};
export interface Platform {
  native: boolean;
  speech: {supported(): boolean; listen(options: {lang?: string; timeoutMs?: number}): Promise<Alternative[]>; abort(): Promise<void>};
  voice: {speak(text: string, lang?: string): Promise<void>; playClip(hash: string): Promise<void>; playUrl(url: string): Promise<void>; stopAll(): Promise<void>; preload(): Promise<void>; unlock(): void; unlocked(): boolean; isSpeaking(): boolean};
  reminders: {syncSchedule(schedule: Schedule): Promise<void>; onOpen(handler: (item: ScheduleItem)=>void): ()=>void; initialize(): Promise<void>};
  device: {keepAwake(on: boolean): Promise<void>; call(phone: string): void; ready(): Promise<void>; permissions(request?: boolean): Promise<PermissionStatus>; exactAlarmSettings(): Promise<void>};
  net: {online(): Promise<boolean>; onChange(handler: (online: boolean)=>void): Promise<()=>void>};
  storage: {get(key: string): Promise<string|null>; set(key: string, value: string): Promise<void>; remove(key: string): Promise<void>};
}
