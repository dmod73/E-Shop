using System;
using System.Collections.Generic;
using EShopSimulator.Models;

namespace EShopSimulator.Services
{
    public partial class EShop
    {
        // Campos relacionados con el inventario
        private int _itemsPerPage = 3;
        private int _currentInventoryPage = 1;
        private List<Item> _inventoryView = new List<Item>();

        // Inicializar inventario con productos
        private void InitializeInventory()
        {
            Inventory.Add(
                new Item("Mouse Gamer", "Mouse óptico con iluminación RGB", 19.99m, 4, new DateTime(2024, 1, 15)),
                15
            );

            Inventory.Add(
                new Item("Teclado Mecánico", "Teclado mecánico con switches azules", 49.99m, 5, new DateTime(2024, 3, 22)),
                10
            );

            Inventory.Add(
                new Item("Audífonos Inalámbricos", "Audífonos Bluetooth con cancelación de ruido", 39.50m, 4, new DateTime(2024, 2, 10)),
                20
            );

            Inventory.Add(
                new Item("Monitor 24\"", "Monitor LED Full HD 1920x1080", 129.99m, 5, new DateTime(2023, 11, 5)),
                8
            );

            Inventory.Add(
                new Item("Webcam HD", "Webcam 1080p con micrófono integrado", 29.99m, 3, new DateTime(2024, 4, 18)),
                12
            );

            ResetInventoryView();
        }

        // Reiniciar vista de inventario
        private void ResetInventoryView()
        {
            _inventoryView.Clear();
            foreach (var item in Inventory.Keys)
            {
                _inventoryView.Add(item);
            }
            _currentInventoryPage = 1;
        }

        // Menú de inventario
        private void RunInventoryMenu()
        {
            while (true)
            {
                ShowInventoryPage();

                Console.WriteLine();
                Console.WriteLine("========== OPCIONES ==========");
                Console.WriteLine("1) Página siguiente");
                Console.WriteLine("2) Página anterior");
                Console.WriteLine("3) Ir a una página específica");
                Console.WriteLine("4) Cambiar tamaño de página");
                Console.WriteLine("5) Ordenar inventario");
                Console.WriteLine("6) Buscar / filtrar");
                Console.WriteLine("7) Limpiar filtro");
                Console.WriteLine("8) Ver detalles de un ítem");
                Console.WriteLine("9) Añadir ítem al carrito");
                Console.WriteLine("10) Volver al menú principal");
                Console.WriteLine("==============================");
                Console.WriteLine();

                int option = InputHelper.GetIntInRange("Selecciona una opción (1-10): ", 1, 10);

                switch (option)
                {
                    case 1:
                        GoToNextInventoryPage();
                        break;
                    case 2:
                        GoToPreviousInventoryPage();
                        break;
                    case 3:
                        GoToInventoryPage();
                        break;
                    case 4:
                        ChangeInventoryItemsPerPage();
                        break;
                    case 5:
                        SortInventory();
                        break;
                    case 6:
                        FilterInventoryByText();
                        break;
                    case 7:
                        ClearInventoryFilter();
                        break;
                    case 8:
                        ShowItemDetailsFromCurrentPage();
                        break;
                    case 9:
                        AddItemToCartFromInventory();
                        break;
                    case 10:
                        return;
                }
            }
        }

        // Mostrar página de inventario
        private void ShowInventoryPage()
        {
            Console.Clear();
            Console.WriteLine("========================================");
            Console.WriteLine("  INVENTARIO (PAGINADO)");
            Console.WriteLine("========================================");
            Console.WriteLine();
            ShowBudgetSummary();

            int totalItems = _inventoryView.Count;

            if (totalItems == 0)
            {
                Console.WriteLine("No hay productos en el inventario o no hay resultados para el filtro actual.");
                return;
            }

            int totalPages = GetTotalPages(totalItems, _itemsPerPage);

            if (_currentInventoryPage < 1)
            {
                _currentInventoryPage = 1;
            }
            if (_currentInventoryPage > totalPages)
            {
                _currentInventoryPage = totalPages;
            }

            int startIndex = (_currentInventoryPage - 1) * _itemsPerPage;
            int endIndex = Math.Min(startIndex + _itemsPerPage, totalItems);

            Console.WriteLine($"Página {_currentInventoryPage} de {totalPages} (Items {startIndex + 1}-{endIndex} de {totalItems})");
            Console.WriteLine();
            Console.WriteLine("# | Nombre                    | Precio    | Rating | Stock");
            Console.WriteLine("--+---------------------------+-----------+--------+------");

            for (int i = startIndex; i < endIndex; i++)
            {
                Item item = _inventoryView[i];
                int stock = Inventory[item];
                string name = Truncate(item.Name, 25);
                Console.WriteLine($"{i + 1,-2}| {name,-25} | {item.Price,9:C} | {item.Rating}/5    | {stock,4}");
            }
        }

        // Navegar a la siguiente página
        private void GoToNextInventoryPage()
        {
            int totalItems = _inventoryView.Count;
            if (totalItems == 0) return;

            int totalPages = GetTotalPages(totalItems, _itemsPerPage);

            if (_currentInventoryPage < totalPages)
            {
                _currentInventoryPage++;
            }
            else
            {
                Console.WriteLine();
                Console.WriteLine("Ya estás en la última página.");
                PressEnterToContinue();
            }
        }

        // Navegar a la página anterior
        private void GoToPreviousInventoryPage()
        {
            if (_currentInventoryPage > 1)
            {
                _currentInventoryPage--;
            }
            else
            {
                Console.WriteLine();
                Console.WriteLine("Ya estás en la primera página.");
                PressEnterToContinue();
            }
        }

        // Ir a una página específica
        private void GoToInventoryPage()
        {
            int totalItems = _inventoryView.Count;
            if (totalItems == 0)
            {
                Console.WriteLine();
                Console.WriteLine("No hay páginas disponibles.");
                PressEnterToContinue();
                return;
            }

            int totalPages = GetTotalPages(totalItems, _itemsPerPage);

            Console.WriteLine();
            int page = InputHelper.GetIntInRange($"Ingresa el número de página (1-{totalPages}): ", 1, totalPages);
            _currentInventoryPage = page;
        }

        // Cambiar cantidad de ítems por página
        private void ChangeInventoryItemsPerPage()
        {
            Console.WriteLine();
            int newSize = InputHelper.GetIntInRange("¿Cuántos ítems por página deseas ver? (1-10): ", 1, 10);
            _itemsPerPage = newSize;
            _currentInventoryPage = 1;
            Console.WriteLine();
            Console.WriteLine($"Tamaño de página actualizado a {_itemsPerPage} ítems.");
            PressEnterToContinue();
        }

        // Ordenar inventario
        private void SortInventory()
        {
            Console.Clear();
            Console.WriteLine("========================================");
            Console.WriteLine("  ORDENAR INVENTARIO");
            Console.WriteLine("========================================");
            Console.WriteLine();
            Console.WriteLine("1) Nombre (A-Z)");
            Console.WriteLine("2) Nombre (Z-A)");
            Console.WriteLine("3) Precio (menor a mayor)");
            Console.WriteLine("4) Precio (mayor a menor)");
            Console.WriteLine("5) Rating (menor a mayor)");
            Console.WriteLine("6) Rating (mayor a menor)");
            Console.WriteLine("7) Fecha (más antiguo primero)");
            Console.WriteLine("8) Fecha (más reciente primero)");
            Console.WriteLine("9) Volver");
            Console.WriteLine();

            int option = InputHelper.GetIntInRange("Selecciona una opción (1-9): ", 1, 9);

            switch (option)
            {
                case 1:
                    _inventoryView.Sort((a, b) => string.Compare(a.Name, b.Name, StringComparison.OrdinalIgnoreCase));
                    break;
                case 2:
                    _inventoryView.Sort((a, b) => string.Compare(b.Name, a.Name, StringComparison.OrdinalIgnoreCase));
                    break;
                case 3:
                    _inventoryView.Sort((a, b) => a.Price.CompareTo(b.Price));
                    break;
                case 4:
                    _inventoryView.Sort((a, b) => b.Price.CompareTo(a.Price));
                    break;
                case 5:
                    _inventoryView.Sort((a, b) => a.Rating.CompareTo(b.Rating));
                    break;
                case 6:
                    _inventoryView.Sort((a, b) => b.Rating.CompareTo(a.Rating));
                    break;
                case 7:
                    _inventoryView.Sort((a, b) => a.Date.CompareTo(b.Date));
                    break;
                case 8:
                    _inventoryView.Sort((a, b) => b.Date.CompareTo(a.Date));
                    break;
                case 9:
                    return;
            }

            if (option != 9)
            {
                _currentInventoryPage = 1;
                Console.WriteLine();
                Console.WriteLine("Inventario ordenado correctamente.");
                PressEnterToContinue();
            }
        }

        // Filtrar inventario por texto
        private void FilterInventoryByText()
        {
            Console.WriteLine();
            string searchText = InputHelper.GetNonEmptyString("Escribe texto a buscar: ");

            List<Item> filteredItems = new List<Item>();

            foreach (var item in Inventory.Keys)
            {
                if (item.Name.IndexOf(searchText, StringComparison.OrdinalIgnoreCase) >= 0 ||
                    item.Description.IndexOf(searchText, StringComparison.OrdinalIgnoreCase) >= 0)
                {
                    filteredItems.Add(item);
                }
            }

            if (filteredItems.Count == 0)
            {
                Console.WriteLine();
                Console.WriteLine("No se encontraron resultados para ese texto.");
                PressEnterToContinue();
            }
            else
            {
                _inventoryView = filteredItems;
                _currentInventoryPage = 1;
                Console.WriteLine();
                Console.WriteLine($"Se encontraron {filteredItems.Count} producto(s).");
                PressEnterToContinue();
            }
        }

        // Limpiar filtro de inventario
        private void ClearInventoryFilter()
        {
            ResetInventoryView();
            Console.WriteLine();
            Console.WriteLine("Filtro limpiado. Mostrando todo el inventario.");
            PressEnterToContinue();
        }

        // Mostrar detalles de un ítem desde la página actual
        private void ShowItemDetailsFromCurrentPage()
        {
            int totalItems = _inventoryView.Count;
            if (totalItems == 0)
            {
                Console.WriteLine();
                Console.WriteLine("No hay ítems disponibles para ver detalles.");
                PressEnterToContinue();
                return;
            }

            Console.WriteLine();
            int itemNumber = InputHelper.GetIntInRange($"Ingresa el número del ítem (1-{totalItems}): ", 1, totalItems);
            Item selectedItem = _inventoryView[itemNumber - 1];
            int stock = Inventory[selectedItem];

            ShowItemDetails(selectedItem, stock);
        }

        // Mostrar detalles de un ítem
        private void ShowItemDetails(Item item, int stock)
        {
            Console.Clear();
            Console.WriteLine("========================================");
            Console.WriteLine("  DETALLES DEL PRODUCTO");
            Console.WriteLine("========================================");
            Console.WriteLine();
            Console.WriteLine($"Nombre:       {item.Name}");
            Console.WriteLine($"Descripción:  {item.Description}");
            Console.WriteLine($"Precio:       {item.Price:C}");
            Console.WriteLine($"Rating:       {item.Rating}/5");
            Console.WriteLine($"Fecha:        {item.Date:dd/MM/yyyy}");
            Console.WriteLine($"En stock:     {stock} unidades");
            Console.WriteLine();
            PressEnterToContinue("Presiona ENTER para regresar...");
        }

        // Añadir ítem al carrito desde inventario
        private void AddItemToCartFromInventory()
        {
            ShowInventoryPage();

            int totalItems = _inventoryView.Count;
            if (totalItems == 0)
            {
                Console.WriteLine();
                Console.WriteLine("No hay ítems disponibles para añadir.");
                PressEnterToContinue();
                return;
            }

            Console.WriteLine();
            int itemNumber = InputHelper.GetIntInRange($"Ingresa el número del ítem que deseas añadir (1-{totalItems}): ", 1, totalItems);
            Item selectedItem = _inventoryView[itemNumber - 1];

            int stockTotal = Inventory[selectedItem];
            int quantityInCart = Customer.GetQuantityInCart(selectedItem);
            int maxToAdd = stockTotal - quantityInCart;

            if (maxToAdd <= 0)
            {
                Console.WriteLine();
                Console.WriteLine("No hay más unidades disponibles para añadir (ya alcanzaste el máximo en tu carrito).");
                PressEnterToContinue();
                return;
            }

            Console.WriteLine();
            Console.WriteLine($"Producto: {selectedItem.Name}");
            Console.WriteLine($"Stock total: {stockTotal}");
            Console.WriteLine($"En tu carrito: {quantityInCart}");
            Console.WriteLine($"Puedes añadir hasta: {maxToAdd} unidades");
            Console.WriteLine();

            int quantityToAdd = InputHelper.GetIntInRange($"¿Cuántas unidades quieres añadir? (1-{maxToAdd}, 0 para cancelar): ", 0, maxToAdd);

            if (quantityToAdd == 0)
            {
                Console.WriteLine();
                Console.WriteLine("Operación cancelada.");
                PressEnterToContinue();
                return;
            }

            int newQuantity = quantityInCart + quantityToAdd;
            Customer.SetQuantityInCart(selectedItem, newQuantity);

            Console.WriteLine();
            Console.WriteLine($"¡Éxito! Se añadieron {quantityToAdd} unidad(es) de '{selectedItem.Name}'.");
            Console.WriteLine($"Total en tu carrito para este producto: {newQuantity} unidad(es).");
            PressEnterToContinue();
        }
    }
}
