import { useEffect, useState } from 'react';
import { BrowserRouter, Routes, Route } from 'react-router-dom';
import Sidebar from './components/Sidebar';
import Dashboard from './pages/Dashboard';
import Playground from './pages/Playground';
import Logs from './pages/Logs';
import Models from './pages/Models';
import Analytics from './pages/Analytics';
import { getApiKey, setApiKey } from './api';
import './index.css';

function KeyGate({ onSaved }) {
  const [value, setValue] = useState('');
  const submit = (e) => {
    e.preventDefault();
    if (value.trim()) {
      setApiKey(value);
      onSaved();
    }
  };
  return (
    <div className="main-content" style={{ maxWidth: 480, margin: '10vh auto' }}>
      <form onSubmit={submit}>
        <h2>Enter your API key</h2>
        <p>
          Use the admin key printed in the backend logs on first start, or create one with
          <code> python manage.py create-key &lt;name&gt;</code>.
        </p>
        <input
          type="password"
          value={value}
          onChange={(e) => setValue(e.target.value)}
          placeholder="ag-..."
          style={{ width: '100%', padding: 8, marginBottom: 12 }}
          autoFocus
        />
        <button type="submit">Continue</button>
      </form>
    </div>
  );
}

export default function App() {
  const [hasKey, setHasKey] = useState(Boolean(getApiKey()));
  useEffect(() => {
    const onAuthRequired = () => setHasKey(false);
    window.addEventListener('aegisnet-auth-required', onAuthRequired);
    return () => window.removeEventListener('aegisnet-auth-required', onAuthRequired);
  }, []);

  if (!hasKey) return <KeyGate onSaved={() => setHasKey(true)} />;

  return (
    <BrowserRouter>
      <div className="app-layout">
        <Sidebar />
        <main className="main-content">
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/playground" element={<Playground />} />
            <Route path="/logs" element={<Logs />} />
            <Route path="/models" element={<Models />} />
            <Route path="/analytics" element={<Analytics />} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  );
}
