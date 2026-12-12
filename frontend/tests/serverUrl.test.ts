import {describe,expect,it,vi} from 'vitest';
vi.mock('../src/platform/storage',()=>({storage:{get:vi.fn(),set:vi.fn(),remove:vi.fn()}}));
import {serverUrl} from '../src/lib/connection';

describe('serverUrl on native',()=>{
  it.each([
    ['https://smriti.example.com','https://smriti.example.com'],
    ['https://smriti.example.com/','https://smriti.example.com'],
    ['http://localhost:3000','http://localhost:3000'],
    ['http://localhost','http://localhost'],
    ['http://127.0.0.1:3000/','http://127.0.0.1:3000'],
    ['http://LOCALHOST:3000','http://localhost:3000'], // hostnames are case-insensitive
  ])('accepts %s',(input,expected)=>{expect(serverUrl(input,true)).toBe(expected)});

  it.each([
    'http://localhost.evil.com',
    'http://localhost.evil.com:3000',
    'http://evil.com/localhost',
    'http://127.0.0.1.nip.io',
    'http://127.0.0.2:3000',
    'http://0.0.0.0:3000',
    'http://[::1]:3000',
    'http://192.168.1.20:3000',
    'http://smriti.example.com',
    'ftp://localhost',
    'file:///etc/hosts',
  ])('rejects plain HTTP or another scheme for %s',input=>{expect(()=>serverUrl(input,true)).toThrow('Use an HTTPS server URL.')});

  it('rejects credentials smuggled before a localhost-looking host',()=>{
    // Resolves to evil.com, not localhost.
    expect(()=>serverUrl('http://localhost@evil.com',true)).toThrow('without a password');
    expect(()=>serverUrl('http://localhost:pw@evil.com',true)).toThrow('without a password');
  });

  it('still rejects query strings and fragments',()=>{
    expect(()=>serverUrl('http://localhost:3000/?x=1',true)).toThrow('without a password, query, or fragment');
    expect(()=>serverUrl('https://smriti.example.com/#a',true)).toThrow('without a password, query, or fragment');
  });
});

describe('serverUrl on the web (unchanged)',()=>{
  it('allows plain HTTP to any host',()=>{
    expect(serverUrl('http://192.168.1.20:3000',false)).toBe('http://192.168.1.20:3000');
    expect(serverUrl('http://localhost.evil.com',false)).toBe('http://localhost.evil.com');
  });
  it('rejects non-HTTP schemes',()=>{
    expect(()=>serverUrl('ftp://localhost',false)).toThrow('Use an HTTPS server URL.');
  });
});
