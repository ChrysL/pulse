import { useState, useEffect } from 'react';
import { Layout } from './components/Layout';
import { ChatInterface } from './components/ChatInterface';
import { ActivitySidebar } from './components/ActivitySidebar';
import { Login } from './components/Login';

export interface Activity {
  id: number;
  name: string;
  type: string;
  start_date: string;
  distance: number;
  moving_time: number;
  elapsed_time: number;
  total_elevation_gain: number;
  polyline?: string;
  photos?: string[] | null;
}

function App() {
  const [currentActivity, setCurrentActivity] = useState<Activity | null>(null);
  const [isAuthenticated, setIsAuthenticated] = useState<boolean | null>(null);

  // Check authentication on mount
  useEffect(() => {
    checkAuth();
  }, []);

  const checkAuth = async () => {
    try {
      const response = await fetch('/api/check-auth', {
        credentials: 'include'
      });
      const data = await response.json();
      setIsAuthenticated(data.authenticated);
    } catch (error) {
      console.error('Auth check failed:', error);
      setIsAuthenticated(false);
    }
  };

  const handleLogin = () => {
    setIsAuthenticated(true);
  };

  // Show loading while checking auth
  if (isAuthenticated === null) {
    return (
      <div className="min-h-screen bg-slate-900 flex items-center justify-center">
        <div className="text-slate-400">Loading...</div>
      </div>
    );
  }

  // Show login if not authenticated
  if (!isAuthenticated) {
    return <Login onLogin={handleLogin} />;
  }

  // Show main app if authenticated
  return (
    <Layout>
      {/* Chat Area - Spans 8 columns */}
      <div className="lg:col-span-8 h-[calc(100vh-8rem)]">
        <ChatInterface onActivityUpdate={setCurrentActivity} />
      </div>

      {/* Sidebar Area - Spans 4 columns */}
      <div className="lg:col-span-4 h-[calc(100vh-8rem)]">
        <ActivitySidebar activity={currentActivity} />
      </div>
    </Layout>
  );
}

export default App;
