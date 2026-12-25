import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, RouterProvider } from "react-router-dom";
import "./styles/index.css";
import { AppShell } from "@/components/AppShell";
import { ToastProvider } from "@/components/ui";
import Home from "@/pages/Home";
import AlbumPage from "@/pages/Album";
import ArtistPage from "@/pages/Artist";
import SearchPage from "@/pages/Search";
import ChartsPage from "@/pages/Charts";
import TastePage from "@/pages/Taste";
import StatsPage from "@/pages/Stats";
import DiscoverPage from "@/pages/Discover";
import ProfilePage from "@/pages/Profile";
import ListPage from "@/pages/ListPage";
import SettingsPage from "@/pages/Settings";
import AdminPage from "@/pages/Admin";
import AuthPage from "@/pages/Auth";
import NotFound from "@/pages/NotFound";
import { Boot } from "@/components/Boot";

const router = createBrowserRouter([
  { path: "/login", element: <AuthPage mode="login" /> },
  { path: "/register", element: <AuthPage mode="register" /> },
  {
    element: <AppShell />,
    children: [
      { path: "/", element: <Home /> },
      { path: "/search", element: <SearchPage /> },
      { path: "/charts", element: <ChartsPage /> },
      { path: "/album/:id", element: <AlbumPage /> },
      { path: "/artist/:id", element: <ArtistPage /> },
      { path: "/u/:username", element: <ProfilePage /> },
      { path: "/list/:id", element: <ListPage /> },
      { path: "/me/taste", element: <TastePage /> },
      { path: "/me/stats", element: <StatsPage /> },
      { path: "/me/discover", element: <DiscoverPage /> },
      { path: "/settings", element: <SettingsPage /> },
      { path: "/admin", element: <AdminPage /> },
      { path: "*", element: <NotFound /> },
    ],
  },
]);

// Spotify приймає лише loopback-адресу 127.0.0.1, тож і cookie мають бути на ній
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
