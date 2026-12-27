import { lazy, StrictMode, Suspense, type ComponentType } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, RouterProvider } from "react-router-dom";
import "./styles/index.css";
import { AppShell } from "@/components/AppShell";
import { Skeleton, ToastProvider } from "@/components/ui";
import Home from "@/pages/Home";
import AlbumPage from "@/pages/Album";
import ArtistPage from "@/pages/Artist";
import SearchPage from "@/pages/Search";
import ListPage from "@/pages/ListPage";
import AuthPage from "@/pages/Auth";
import { ForgotPage, ResetPage } from "@/pages/Password";
import NotFound from "@/pages/NotFound";
import { Boot } from "@/components/Boot";

// Решта сторінок довантажується, коли їх відкривають: на головній їхній код і графіки не потрібні
const page = (load: () => Promise<{ default: ComponentType }>) => {
  const Page = lazy(load);
  return <Suspense fallback={<Skeleton className="h-72" />}><Page /></Suspense>;
};

const router = createBrowserRouter([
  { path: "/login", element: <AuthPage mode="login" /> },
  { path: "/register", element: <AuthPage mode="register" /> },
  { path: "/forgot", element: <ForgotPage /> },
  { path: "/reset", element: <ResetPage /> },
  {
    element: <AppShell />,
    children: [
      { path: "/", element: <Home /> },
      { path: "/search", element: <SearchPage /> },
      { path: "/charts", element: page(() => import("@/pages/Charts")) },
      { path: "/album/:id", element: <AlbumPage /> },
      { path: "/artist/:id", element: <ArtistPage /> },
      { path: "/u/:username", element: page(() => import("@/pages/Profile")) },
      { path: "/list/:id", element: <ListPage /> },
      { path: "/me/taste", element: page(() => import("@/pages/Taste")) },
      { path: "/me/stats", element: page(() => import("@/pages/Stats")) },
      { path: "/me/artists", element: page(() => import("@/pages/FavouriteArtists")) },
      { path: "/me/year", element: page(() => import("@/pages/Year")) },
      { path: "/me/notifications", element: page(() => import("@/pages/Notifications")) },
      { path: "/compare/:username", element: page(() => import("@/pages/Compare")) },
      { path: "/settings", element: page(() => import("@/pages/Settings")) },
      { path: "/admin", element: page(() => import("@/pages/Admin")) },
      { path: "*", element: <NotFound /> },
    ],
  },
]);

// Одна адреса для всіх: cookie входу на localhost і 127.0.0.1 різні
if (location.hostname === "localhost") location.replace(location.href.replace("//localhost", "//127.0.0.1"));

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ToastProvider>
      <Boot>
        <RouterProvider router={router} />
      </Boot>
    </ToastProvider>
  </StrictMode>,
);
