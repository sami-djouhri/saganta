import './probe.css';
import { mount } from 'svelte';
import ZustandProbe from './ZustandProbe.svelte';

mount(ZustandProbe, { target: document.getElementById('probe')! });
