import {
  ColumnDef,
  SortingState,
  flexRender,
  getCoreRowModel,
  getFilteredRowModel,
  getPaginationRowModel,
  getSortedRowModel,
  useReactTable,
} from "@tanstack/react-table";
import { useMemo, useState } from "react";

export function DataTable<T extends object>({
  data,
  columns,
  searchPlaceholder = "Filter rows",
  getRowId,
  selectedRowId,
  onRowClick,
}: {
  data: T[];
  columns: ColumnDef<T, any>[];
  searchPlaceholder?: string;
  getRowId?: (row: T, index: number) => string;
  selectedRowId?: string;
  onRowClick?: (row: T) => void;
}) {
  const [globalFilter, setGlobalFilter] = useState("");
  const [sorting, setSorting] = useState<SortingState>([]);

  const table = useReactTable({
    data,
    columns,
    state: { globalFilter, sorting },
    onGlobalFilterChange: setGlobalFilter,
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getPaginationRowModel: getPaginationRowModel(),
    globalFilterFn: "includesString",
    getRowId,
  });

  const pageInfo = useMemo(
    () => `${table.getState().pagination.pageIndex + 1} / ${table.getPageCount() || 1}`,
    [table],
  );

  return (
    <div className="space-y-3">
      <input
        className="app-input max-w-sm"
        value={globalFilter}
        onChange={(event) => setGlobalFilter(event.target.value)}
        placeholder={searchPlaceholder}
      />
      <div className="overflow-x-auto rounded-2xl border border-slate-800">
        <table className="min-w-full text-left text-sm">
          <thead className="bg-slate-950/70 text-slate-400">
            {table.getHeaderGroups().map((headerGroup) => (
              <tr key={headerGroup.id}>
                {headerGroup.headers.map((header) => {
                  const canSort = header.column.getCanSort();
                  const sort = header.column.getIsSorted();
                  return (
                    <th key={header.id} className="border-b border-slate-800 px-3 py-2 font-medium">
                      {header.isPlaceholder ? null : (
                        <button
                          className={`flex items-center gap-2 ${canSort ? "hover:text-white" : ""}`}
                          disabled={!canSort}
                          onClick={header.column.getToggleSortingHandler()}
                          type="button"
                        >
                          {flexRender(header.column.columnDef.header, header.getContext())}
                          <span className="text-xs text-slate-500">
                            {sort === "asc" ? "▲" : sort === "desc" ? "▼" : canSort ? "↕" : ""}
                          </span>
                        </button>
                      )}
                    </th>
                  );
                })}
              </tr>
            ))}
          </thead>
          <tbody>
            {table.getRowModel().rows.map((row) => {
              const isSelected = selectedRowId ? row.id === selectedRowId : false;
              return (
                <tr
                  key={row.id}
                  className={`border-b border-slate-900/80 ${onRowClick ? "cursor-pointer hover:bg-slate-900/60" : ""} ${
                    isSelected ? "bg-sky-500/10" : ""
                  }`}
                  onClick={() => onRowClick?.(row.original)}
                >
                  {row.getVisibleCells().map((cell) => (
                    <td key={cell.id} className="px-3 py-2 align-top text-slate-200">
                      {flexRender(cell.column.columnDef.cell, cell.getContext())}
                    </td>
                  ))}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <div className="flex items-center justify-between gap-3 text-sm text-slate-400">
        <div>Page {pageInfo}</div>
        <div className="flex gap-2">
          <button className="app-button-secondary" onClick={() => table.previousPage()} disabled={!table.getCanPreviousPage()}>
            Previous
          </button>
          <button className="app-button-secondary" onClick={() => table.nextPage()} disabled={!table.getCanNextPage()}>
            Next
          </button>
        </div>
      </div>
    </div>
  );
}
