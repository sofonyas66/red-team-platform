'use client';

import { useState } from 'react';
import { ShieldCheck, Lock, Mail, Loader2, AlertCircle } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { useAuth } from '@/lib/auth-context';

export default function LoginPage() {
  const { login } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);

    try {
      await login({ username: email, password });
    } catch (err: any) {
      console.error('Login error:', err);
      setError(err.response?.data?.detail || 'Invalid credentials. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen app-shell flex items-center justify-center p-4">
      <div className="w-full max-w-sm">
        <div className="text-center mb-8">
          <div className="inline-flex items-center justify-center gap-2.5 mb-3">
            <div className="brand-mark h-6 gap-1">
              <span className="h-3 opacity-50 w-1" />
              <span className="h-5 w-1" />
              <span className="h-4 opacity-80 w-1" />
            </div>
            <div className="text-left">
              <strong className="block text-sm font-semibold tracking-wider">ETHIO</strong>
              <span className="block text-xs font-medium text-emerald-400 -mt-0.5">RTAP</span>
            </div>
          </div>
          <h1 className="text-xl font-semibold tracking-tight text-white">Sign in</h1>
          <p className="text-xs text-neutral-400 mt-1">Red team planning and attack surface intelligence</p>
        </div>

        <div className="panel p-6 border border-white/10 bg-[#141415] rounded-lg">
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-neutral-300">
                Email
              </label>
              <div className="relative">
                <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none text-neutral-500">
                  <Mail size={15} />
                </div>
                <input
                  type="email"
                  required
                  placeholder="operator@organization.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="block w-full bg-[#19191b] border border-white/10 rounded-md pl-9 pr-3 py-2 text-sm focus:border-emerald-500/60 outline-none transition-colors placeholder:text-neutral-600 text-white"
                />
              </div>
            </div>

            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <label className="text-xs font-medium text-neutral-300">
                  Password
                </label>
              </div>
              <div className="relative">
                <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none text-neutral-500">
                  <Lock size={15} />
                </div>
                <input
                  type="password"
                  required
                  placeholder="••••••••••••"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="block w-full bg-[#19191b] border border-white/10 rounded-md pl-9 pr-3 py-2 text-sm focus:border-emerald-500/60 outline-none transition-colors placeholder:text-neutral-600 text-white"
                />
              </div>
            </div>

            {error && (
              <div className="p-3 bg-red-500/10 border border-red-500/20 rounded-md flex gap-2.5 items-center">
                <AlertCircle className="text-red-400 shrink-0" size={15} />
                <div className="text-xs text-red-400 font-medium">{error}</div>
              </div>
            )}

            <Button
              type="submit"
              disabled={loading}
              className="w-full h-9 bg-emerald-600 hover:bg-emerald-500 !text-white font-medium text-sm transition-colors mt-2"
            >
              {loading ? (
                <Loader2 className="w-4 h-4 animate-spin text-white" />
              ) : (
                <div className="flex items-center gap-2 text-white">
                  <ShieldCheck size={16} />
                  <span className="text-white">Sign in</span>
                </div>
              )}
            </Button>
          </form>
        </div>
      </div>
    </div>
  );
}
