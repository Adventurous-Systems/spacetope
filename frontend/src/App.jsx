import { useState } from 'react';
import BriefEditor from './components/BriefEditor/BriefEditor';
import AssemblyCanvas from './components/AssemblyCanvas/AssemblyCanvas';
import OptionsGallery from './components/OptionsGallery/OptionsGallery';
import VolumeCanvas from './components/VolumeCanvas/VolumeCanvas';
import VolumePanel from './components/VolumeCanvas/VolumePanel';
import useAppStore from './stores/appStore';

export default function App() {
  const status = useAppStore((s) => s.status);
  const error = useAppStore((s) => s.error);
  const [mode, setMode] = useState('rooms');   // rooms: boxes from contacts; volume: bodies on springs in a void
  return (
    <div className="app">
      <header className="app__header">
        <span className="app__brand">spacetope</span>
        <span className="app__mode">
          <button className={mode === 'rooms' ? 'primary' : ''} onClick={() => setMode('rooms')} data-testid="mode-rooms">rooms</button>
          <button className={mode === 'volume' ? 'primary' : ''} onClick={() => setMode('volume')} data-testid="mode-volume">volume</button>
        </span>
        {mode === 'rooms' && <span className="app__status" data-testid="status">{status}{error ? ` — ${error}` : ''}</span>}
      </header>
      {mode === 'rooms' ? (
        <div className="app__body">
          <aside className="app__left"><BriefEditor /></aside>
          <main className="app__canvas"><AssemblyCanvas /></main>
          <aside className="app__right"><OptionsGallery onOpened={() => setMode('volume')} /></aside>
        </div>
      ) : (
        <div className="app__body app__body--volume">
          <main className="app__canvas"><VolumeCanvas /></main>
          <aside className="app__right"><VolumePanel /></aside>
        </div>
      )}
    </div>
  );
}
