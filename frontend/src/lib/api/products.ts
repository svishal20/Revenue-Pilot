import { apiClient } from "../apiClient";
import { toQueryString } from "../queryString";
import type { Page, ProductOut, ProductPerformanceOut, RelatedProductOut } from "../../types/api";

export interface ListProductsParams {
  page?: number;
  page_size?: number;
  search?: string;
  category?: string;
}

export function listProducts(params?: ListProductsParams): Promise<Page<ProductOut>> {
  return apiClient.get<Page<ProductOut>>(`/api/products${toQueryString({ ...params })}`);
}

export function getProduct(productId: string): Promise<ProductOut> {
  return apiClient.get<ProductOut>(`/api/products/${productId}`);
}

export function getProductPerformance(productId: string): Promise<ProductPerformanceOut> {
  return apiClient.get<ProductPerformanceOut>(`/api/products/${productId}/performance`);
}

export function listRelatedProducts(productId: string): Promise<RelatedProductOut[]> {
  return apiClient.get<RelatedProductOut[]>(`/api/products/${productId}/related`);
}
