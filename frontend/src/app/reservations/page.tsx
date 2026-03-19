"use client";

import { useState, useEffect, useCallback } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import {
  getReservations,
  checkout,
  getStoredUser,
  clearAuth,
  Reservation,
  User,
} from "@/lib/api";

function CountdownTimer({ expiresAt }: { expiresAt: string }) {
  const [timeLeft, setTimeLeft] = useState("");
  const [expired, setExpired] = useState(false);

  useEffect(() => {
    function update() {
      const now = new Date().getTime();
      const expiry = new Date(expiresAt).getTime();
      const diff = expiry - now;

      if (diff <= 0) {
        setTimeLeft("Expired");
        setExpired(true);
        return;
      }

      const minutes = Math.floor(diff / 60000);
      const seconds = Math.floor((diff % 60000) / 1000);
      setTimeLeft(`${minutes}m ${seconds}s remaining`);
    }

    update();
    const interval = setInterval(update, 1000);
    return () => clearInterval(interval);
  }, [expiresAt]);

  return (
    <span
      className={`text-sm font-medium ${
        expired ? "text-red-600" : "text-amber-600"
      }`}
    >
      {timeLeft}
    </span>
  );
}

export default function ReservationsPage() {
  const router = useRouter();
  const [reservations, setReservations] = useState<Reservation[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [user, setUser] = useState<User | null>(null);
  const [checkoutLoading, setCheckoutLoading] = useState<string | null>(null);
  const [message, setMessage] = useState("");

  const fetchReservations = useCallback(async () => {
    try {
      setLoading(true);
      const data = await getReservations();
      setReservations(data);
    } catch (err: unknown) {
      if (err instanceof Error && err.message.includes("401")) {
        clearAuth();
        router.replace("/login");
        return;
      }
      setError(
        err instanceof Error ? err.message : "Failed to load reservations"
      );
    } finally {
      setLoading(false);
    }
  }, [router]);

  useEffect(() => {
    const storedUser = getStoredUser();
    if (!storedUser) {
      router.replace("/login");
      return;
    }
    setUser(storedUser);
    fetchReservations();
  }, [router, fetchReservations]);

  async function handleCheckout(reservationId: string) {
    setCheckoutLoading(reservationId);
    setMessage("");
    setError("");

    try {
      const result = await checkout(reservationId);
      setMessage(result.message || "Checkout successful!");
      fetchReservations();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Checkout failed");
    } finally {
      setCheckoutLoading(null);
    }
  }

  function handleLogout() {
    clearAuth();
    router.replace("/login");
  }

  function statusBadge(status: string) {
    switch (status.toLowerCase()) {
      case "reserved":
        return "bg-amber-100 text-amber-700";
      case "checked_out":
      case "completed":
        return "bg-green-100 text-green-700";
      case "expired":
        return "bg-red-100 text-red-700";
      case "cancelled":
        return "bg-gray-100 text-gray-700";
      default:
        return "bg-gray-100 text-gray-700";
    }
  }

  return (
    <div className="min-h-screen bg-gray-50">
      {/* Header */}
      <header className="bg-gray-900 text-white shadow-lg">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex items-center justify-between h-16">
            <h1 className="text-xl font-bold tracking-tight">
              Inventory Reservation System
            </h1>
            <nav className="flex items-center gap-6">
              <Link
                href="/products"
                className="text-gray-300 hover:text-white transition"
              >
                Products
              </Link>
              <Link
                href="/reservations"
                className="text-white font-medium border-b-2 border-indigo-400 pb-0.5"
              >
                My Reservations
              </Link>
              <span className="text-gray-400 text-sm">
                {user?.username}
              </span>
              <button
                onClick={handleLogout}
                className="text-gray-300 hover:text-white text-sm bg-gray-800 px-3 py-1.5 rounded-lg transition hover:bg-gray-700"
              >
                Logout
              </button>
            </nav>
          </div>
        </div>
      </header>

      {/* Content */}
      <main className="max-w-5xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <h2 className="text-2xl font-bold text-gray-900 mb-8">
          My Reservations
        </h2>

        {message && (
          <div className="bg-green-50 border border-green-200 text-green-700 px-4 py-3 rounded-lg mb-6">
            {message}
          </div>
        )}

        {error && (
          <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-3 rounded-lg mb-6">
            {error}
          </div>
        )}

        {loading ? (
          <div className="flex justify-center py-20">
            <div className="animate-spin rounded-full h-10 w-10 border-b-2 border-indigo-600"></div>
          </div>
        ) : reservations.length === 0 ? (
          <div className="text-center py-20">
            <div className="text-gray-400 mb-4">
              <svg
                className="w-16 h-16 mx-auto"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={1.5}
                  d="M20 7l-8-4-8 4m16 0l-8 4m8-4v10l-8 4m0-10L4 7m8 4v10M4 7v10l8 4"
                />
              </svg>
            </div>
            <p className="text-lg text-gray-500">
              You have no reservations yet.
            </p>
            <Link
              href="/products"
              className="inline-block mt-4 text-indigo-600 font-medium hover:text-indigo-500"
            >
              Browse products to get started
            </Link>
          </div>
        ) : (
          <div className="space-y-4">
            {reservations.map((reservation) => (
              <div
                key={reservation.id}
                className="bg-white rounded-xl shadow-sm border border-gray-200 p-6"
              >
                <div className="flex items-start justify-between">
                  <div className="flex-1">
                    <div className="flex items-center gap-3">
                      <h3 className="text-lg font-semibold text-gray-900">
                        Reservation #{reservation.id.slice(0, 8)}
                      </h3>
                      <span
                        className={`text-xs font-medium px-2.5 py-0.5 rounded-full capitalize ${statusBadge(
                          reservation.status
                        )}`}
                      >
                        {reservation.status.replace("_", " ")}
                      </span>
                    </div>

                    <div className="mt-3 grid grid-cols-2 sm:grid-cols-4 gap-4 text-sm">
                      <div>
                        <p className="text-gray-500">Product ID</p>
                        <p className="font-medium text-gray-900" title={reservation.product_id}>
                          {reservation.product_id.slice(0, 8)}...
                        </p>
                      </div>
                      <div>
                        <p className="text-gray-500">Quantity</p>
                        <p className="font-medium text-gray-900">
                          {reservation.quantity}
                        </p>
                      </div>
                      <div>
                        <p className="text-gray-500">Created</p>
                        <p className="font-medium text-gray-900">
                          {new Date(reservation.created_at).toLocaleString()}
                        </p>
                      </div>
                      <div>
                        <p className="text-gray-500">Expires</p>
                        <p className="font-medium text-gray-900">
                          {new Date(reservation.expires_at).toLocaleString()}
                        </p>
                      </div>
                    </div>

                    {reservation.status.toLowerCase() === "reserved" && (
                      <div className="mt-3">
                        <CountdownTimer expiresAt={reservation.expires_at} />
                      </div>
                    )}
                  </div>

                  {reservation.status.toLowerCase() === "reserved" && (
                    <button
                      onClick={() => handleCheckout(reservation.id)}
                      disabled={checkoutLoading === reservation.id}
                      className="ml-4 bg-green-600 text-white px-5 py-2 rounded-lg font-medium hover:bg-green-700 transition disabled:opacity-50 disabled:cursor-not-allowed whitespace-nowrap"
                    >
                      {checkoutLoading === reservation.id ? (
                        <span className="flex items-center gap-2">
                          <span className="animate-spin rounded-full h-4 w-4 border-b-2 border-white"></span>
                          Processing...
                        </span>
                      ) : (
                        "Checkout"
                      )}
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </main>
    </div>
  );
}
