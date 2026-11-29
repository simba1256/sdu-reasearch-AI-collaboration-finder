import {
  createContext,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import {
  api,
  ApiError,
  errorMessage,
  type User,
  type AuthResult,
} from "../api/client";
const AuthContext = createContext<{
  user: User | null;
  loading: boolean;
  error: string;
  authenticate: (result: AuthResult) => void;
  setUser: (user: User) => void;
  logout: () => void;
}>({
  user: null,
  loading: true,
  error: "",
  authenticate: () => {},
  setUser: () => {},
  logout: () => {},
});
export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(() =>
    Boolean(localStorage.getItem("accessToken")),
  );
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    const expire = () => {
      setUser(null);
      setError("");
    };
    window.addEventListener("session-expired", expire);
    if (localStorage.getItem("accessToken"))
      api<User>("/users/me")
        .then((u) => {
          if (active) setUser(u);
        })
        .catch((e) => {
          if (active && !(e instanceof ApiError && e.status === 401))
            setError(errorMessage(e));
        })
        .finally(() => {
          if (active) setLoading(false);
        });
    return () => {
      active = false;
      window.removeEventListener("session-expired", expire);
    };
  }, []);
  function logout() {
    localStorage.removeItem("accessToken");
    sessionStorage.removeItem("researchQuery");
    setUser(null);
    setError("");
  }
  function authenticate(result: AuthResult) {
    localStorage.setItem("accessToken", result.access_token);
    setUser(result.user);
    setError("");
  }
  return (
    <AuthContext.Provider
      value={{ user, loading, error, authenticate, setUser, logout }}
    >
      {children}
    </AuthContext.Provider>
  );
}
// Context hook shares this module with its provider.
// eslint-disable-next-line react-refresh/only-export-components
export const useAuth = () => useContext(AuthContext);
