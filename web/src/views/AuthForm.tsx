import { useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Aperture, ArrowRight, CalendarPlus, Eye, EyeOff, Image, ScanFace } from 'lucide-react';
import GlassCard from '../components/GlassCard';
import { useAuthContext } from '../context/AuthContext';

const initial = { username: '', email: '', password: '', confirm: '' };
type Field = keyof typeof initial;

function Strength({ password }: { password: string }) {
  const length = [...password].length;
  const varied = new Set(password).size >= 8;
  const level = length < 8 || !varied ? 1 : length < 12 ? 2 : length < 16 ? 3 : 4;
  return (
    <div className="auth-strength" data-level={level} aria-live="polite">
      <span aria-hidden="true"><i style={{ width: level * 25 + '%' }} /></span>
      {['', 'Weak', 'Fair', 'Good', 'Strong'][level]}
    </div>
  );
}

export default function AuthForm({ registering = false }: { registering?: boolean }) {
  const { login, register } = useAuthContext();
  const navigate = useNavigate();
  const [values, setValues] = useState(initial);
  const [visible, setVisible] = useState<Partial<Record<Field, boolean>>>({});
  const [touched, setTouched] = useState<Partial<Record<Field, boolean>>>({});
  const [consent, setConsent] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const [busy, setBusy] = useState(false);
  const [banner, setBanner] = useState('');
  const { username, email, password, confirm } = values;
  const title = registering ? 'Create Account' : 'Sign In';
  const errors: Partial<Record<Field | 'consent', string>> = {};

  if (!username.trim()) errors.username = registering ? 'Choose a username.' : 'Enter your email or username.';
  if (!password) errors.password = 'Enter your password.';
  if (registering) {
    const size = [...username.trim()].length;
    if (size < 3 || size > 100) errors.username = 'Use 3 to 100 characters.';
    if (username.includes('@')) errors.username = 'Choose a username without @.';
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) errors.email = 'Enter a valid email address.';
    if (!password.trim() || [...password].length < 8) errors.password = 'Use at least 8 characters, including a non-space character.';
    if (new TextEncoder().encode(password).length > 72) errors.password = 'Use at most 72 bytes. Some characters take multiple bytes.';
    if (!confirm || confirm !== password) errors.confirm = 'Passwords must match.';
    if (!consent) errors.consent = 'Consent is required to create an account.';
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setSubmitted(true);
    setBanner('');
    const first = Object.keys(errors)[0];
    if (first) {
      event.currentTarget.querySelector<HTMLInputElement>(`[name="${first}"]`)?.focus();
      return;
    }
    setBusy(true);
    try {
      if (registering) await register(username, email, password);
      else await login(username, password);
      navigate('/');
    } catch (error) {
      setBanner(error instanceof Error ? error.message : 'Please try again.');
      setBusy(false);
    }
  }

  function field(name: Field, label: string, placeholder: string) {
    const secret = name === 'password' || name === 'confirm';
    const error = (submitted || touched[name] || (name === 'confirm' && confirm)) && errors[name];
    const Toggle = visible[name] ? EyeOff : Eye;
    return (
      <div className="input-container">
        <label className="input-label" htmlFor={name}>{label}</label>
        <div className="auth-control">
          <input
            id={name} name={name} required readOnly={busy}
            className="form-input" placeholder={placeholder}
            type={secret && !visible[name] ? 'password' : name === 'email' ? 'email' : 'text'}
            autoComplete={secret ? registering ? 'new-password' : 'current-password' : name}
            autoCapitalize="none" spellCheck={false}
            minLength={registering && secret ? 8 : undefined}
            aria-invalid={!!error} aria-describedby={error ? name + '-error' : undefined}
            value={values[name]}
            onBlur={() => setTouched({ ...touched, [name]: true })}
            onChange={event => {
              setValues({ ...values, [name]: event.target.value });
              setBanner('');
            }}
          />
          {secret && (
            <button type="button" aria-label={`${visible[name] ? 'Hide' : 'Show'} ${name === 'confirm' ? 'confirmed password' : 'password'}`}
              onClick={() => setVisible({ ...visible, [name]: !visible[name] })}>
              <Toggle size={18} aria-hidden="true" />
            </button>
          )}
        </div>
        {registering && name === 'password' && password && <Strength password={password} />}
        {error && <span className="form-error" id={name + '-error'} role="alert">{error}</span>}
      </div>
    );
  }

  return (
    <div className="auth-container">
      <aside className="auth-brand-side">
        <div className="auth-logo"><Aperture aria-hidden="true" /> Focal</div>
        <div className="auth-story">
          <p>AI event photo distribution</p>
          <h2>One event.<br /><em>Your photos.</em></h2>
          <ol>
            <li><CalendarPlus aria-hidden="true" />Create or join an event</li>
            <li><ScanFace aria-hidden="true" />Upload a selfie</li>
            <li><Image aria-hidden="true" />Get your matched photos automatically</li>
          </ol>
        </div>
      </aside>
      <section className="auth-form-side" aria-labelledby="auth-title">
        <div className="auth-mobile-logo auth-logo"><Aperture aria-hidden="true" /> Focal</div>
        <GlassCard className="auth-card" style={{ padding: 'clamp(20px, 4vw, 36px)' }}>
          <h1 id="auth-title">{title}</h1>
          <p>{registering ? 'Set up your personal photo gallery.' : 'Welcome back to your event galleries.'}</p>
          <form onSubmit={submit} noValidate aria-busy={busy}>
            {banner && <div className="auth-banner" role="alert">{banner}</div>}
            {field('username', registering ? 'Username' : 'Email or username', registering ? 'Choose a username' : 'Email or username')}
            {registering && field('email', 'Email address', 'you@example.com')}
            {field('password', 'Password', registering ? 'At least 8 characters' : 'Enter your password')}
            {registering && <>
              {field('confirm', 'Confirm password', 'Repeat your password')}
              <div>
                <label className="auth-consent">
                  <input type="checkbox" name="consent" required checked={consent} disabled={busy}
                    aria-invalid={submitted && !consent} aria-describedby={submitted && !consent ? 'consent-error' : undefined}
                    onChange={event => setConsent(event.target.checked)} />
                  I consent to Focal processing my biometric face data from selfies and event photos to match me with my photos.
                </label>
                {submitted && !consent && <span className="form-error" role="alert" id="consent-error">{errors.consent}</span>}
              </div>
            </>}
            <button type="submit" className="btn btn-primary" disabled={busy}>
              {busy ? registering ? 'Creating account…' : 'Signing in…' : title}
              {!busy && <ArrowRight size={17} aria-hidden="true" />}
            </button>
          </form>
          <footer>
            {registering ? 'Already have an account?' : 'New to Focal?'}{' '}
            {busy ? null : <Link to={registering ? '/login' : '/register'}>{registering ? 'Sign In' : 'Create Account'}</Link>}
          </footer>
        </GlassCard>
      </section>
    </div>
  );
}
