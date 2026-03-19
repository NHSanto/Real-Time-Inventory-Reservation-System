"use client";

import { useState, useEffect, FormEvent } from "react";
import { useRouter, useParams } from "next/navigation";
import Link from "next/link";
import {
  getProduct,
  createReservation,
  getStoredUser,
  clearAuth,
  Product,
  User,
} from "@/lib/api";

export default function ProductDetailPage() {
  const router = useRouter();
  const params = useParams();
  const productId = params.id as string;

  const [product, setProduct] = useState<Product | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [user, setUser] = useState<User | null>(null);

  // Reserve form
  const [quantity, setQuantity] = useState(1);
  const [reserveLoading, setReserveLoading] = useState(false);
  const [reserveError, setReserveError] = useState("");
  const [reserveSuccess, setReserveSuccess] = useState("");

  useEffect(() => {
    const storedUser = getStoredUser();
    if (!storedUser) {
      router.replace("/login");
      return;
    }
    setUser(storedUser);
    fetchProduct();
  }, [router, productId]);

  async function fetchProduct() {
    try {
      setLoading(true);
      const data = await getProduct(productId);
      setProduct(data);
    } catch (err: unknown) {
      if (err instanceof Error && err.message.includes("401")) {
        clearAuth();
        router.replace("/login");
        return;
      }
      setError(err instanceof Error ? err.message : "Failed to load product");
    } finally {
      setLoading(false);
    }
  }

  async function handleReserve(e: FormEvent) {
    e.preventDefault();
    setReserveError("");
    setReserveSuccess("");
    setReserveLoading(true);

    try {
      const reservation = await createReservation(productId, quantity);
      setReserveSuccess(
        `Reserved ${quantity} unit(s) successfully! Reservation #${reservation.id.slice(0, 8)} expires at ${new Date(reservation.expires_at).toLocaleTimeString()}.`
      );
      setQuantity(1);
      fetchProduct();
    } catch (err: unknown) {
      setReserveError(
        err instanceof Error ? err.message : "Failed to reserve"
      );
    } finally {
      setReserveLoading(false);
    }
  }

  function handleLogout() {
    clearAuth();
    router.replace("/login");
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
                className="text-gray-300 hover:text-white transition"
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
      <main className="max-w-3xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {/* Back link */}
        <Link
          href="/products"
          className="inline-flex items-center gap-1 text-sm text-gray-500 hover:text-gray-700 mb-6 transition"
        >
          <svg
            className="w-4 h-4"
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth={2}
              d="M15 19l-7-7 7-7"
            />
          </svg>
          Back to Products
        </Link>

        {error && (
          <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-3 rounded-lg mb-6">
            {error}
          </div>
        )}

        {loading ? (
          <div className="flex justify-center py-20">
            <div className="animate-spin rounded-full h-10 w-10 border-b-2 border-indigo-600"></div>
          </div>
        ) : product ? (
          <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
            <div className="p-8">
              <div className="flex items-start justify-between">
                <div>
                  <h2 className="text-2xl font-bold text-gray-900">
                    {product.name}
                  </h2>
                  <p className="text-3xl font-bold text-indigo-600 mt-2">
                    ${Number(product.price).toFixed(2)}
                  </p>
                </div>
                <span
                  className={`text-sm font-medium px-3 py-1 rounded-full ${
                    product.available_inventory > 0
                      ? "bg-green-100 text-green-700"
                      : "bg-red-100 text-red-700"
                  }`}
                >
                  {product.available_inventory > 0
                    ? "In Stock"
                    : "Out of Stock"}
                </span>
              </div>

              <div className="mt-6 grid grid-cols-2 gap-4">
                <div className="bg-gray-50 rounded-lg p-4">
                  <p className="text-sm text-gray-500">Total Inventory</p>
                  <p className="text-2xl font-bold text-gray-900">
                    {product.total_inventory}
                  </p>
                </div>
                <div className="bg-gray-50 rounded-lg p-4">
                  <p className="text-sm text-gray-500">Available</p>
                  <p className="text-2xl font-bold text-gray-900">
                    {product.available_inventory}
                  </p>
                </div>
              </div>

              <p className="mt-4 text-sm text-gray-500">
                Added on{" "}
                {new Date(product.created_at).toLocaleDateString("en-US", {
                  year: "numeric",
                  month: "long",
                  day: "numeric",
                })}
              </p>
            </div>

            {/* Reserve Section */}
            <div className="border-t border-gray-200 p-8 bg-gray-50">
              <h3 className="text-lg font-semibold text-gray-900 mb-4">
                Reserve This Product
              </h3>

              {reserveSuccess && (
                <div className="bg-green-50 border border-green-200 text-green-700 px-4 py-3 rounded-lg mb-4 text-sm">
                  {reserveSuccess}
                </div>
              )}

              {reserveError && (
                <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-3 rounded-lg mb-4 text-sm">
                  {reserveError}
                </div>
              )}

              {product.available_inventory > 0 ? (
                <form
                  onSubmit={handleReserve}
                  className="flex items-end gap-4"
                >
                  <div className="flex-1">
                    <label className="block text-sm font-medium text-gray-700 mb-1">
                      Quantity
                    </label>
                    <input
                      type="number"
                      min="1"
                      max={product.available_inventory}
                      required
                      value={quantity}
                      onChange={(e) => setQuantity(parseInt(e.target.value) || 1)}
                      className="w-full px-4 py-2.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none transition"
                    />
                  </div>
                  <button
                    type="submit"
                    disabled={reserveLoading}
                    className="bg-indigo-600 text-white px-6 py-2.5 rounded-lg font-medium hover:bg-indigo-700 transition disabled:opacity-50 disabled:cursor-not-allowed whitespace-nowrap"
                  >
                    {reserveLoading ? (
                      <span className="flex items-center gap-2">
                        <span className="animate-spin rounded-full h-4 w-4 border-b-2 border-white"></span>
                        Reserving...
                      </span>
                    ) : (
                      "Reserve Now"
                    )}
                  </button>
                </form>
              ) : (
                <p className="text-gray-500">
                  This product is currently out of stock and cannot be reserved.
                </p>
              )}
            </div>
          </div>
        ) : (
          <div className="text-center py-20 text-gray-500">
            <p className="text-lg">Product not found.</p>
          </div>
        )}
      </main>
    </div>
  );
}
