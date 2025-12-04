using System;
using System.Collections.Generic;
using EShopSimulator.Models;

namespace EShopSimulator.Services
{
    public partial class EShop
    {
        // Campos relacionados con el carrito
        private int _cartItemsPerPage = 3;
        private int _currentCartPage = 1;
        private List<Item> _cartView = new List<Item>();

        // Menú del carrito
        private void RunCartMenu()
        {
            while (true)
            {
                _cartView.Clear();
                foreach (var item in Customer.Cart.Keys)
                {
                    _cartView.Add(item);
                }

                ShowCartPage();

                Console.WriteLine();
                Console.WriteLine("========== OPCIONES DEL CARRITO ==========");
                Console.WriteLine("1) Página siguiente");
                Console.WriteLine("2) Página anterior");
                Console.WriteLine("3) Ir a una página específica");
                Console.WriteLine("4) Cambiar tamaño de página");
                Console.WriteLine("5) Ver detalles de un ítem del carrito");
                Console.WriteLine("6) Remover o disminuir cantidad de un ítem");
                Console.WriteLine("7) Vaciar todo el carrito");
                Console.WriteLine("8) Volver al menú principal");
                Console.WriteLine("==========================================");
                Console.WriteLine();

                int option = InputHelper.GetIntInRange("Selecciona una opción (1-8): ", 1, 8);

                switch (option)
                {
                    case 1:
                        GoToNextCartPage();
                        break;
                    case 2:
                        GoToPreviousCartPage();
                        break;
                    case 3:
                        GoToCartPage();
                        break;
                    case 4:
                        ChangeCartItemsPerPage();
                        break;
                    case 5:
                        ShowCartItemDetails();
                        break;
                    case 6:
                        RemoveOrDecreaseCartItem();
                        break;
                    case 7:
                        ClearCart();
                        break;
                    case 8:
                        return;
                }
            }
        }

        // Mostrar página del carrito
        private void ShowCartPage()
        {
            Console.Clear();
            Console.WriteLine("========================================");
            Console.WriteLine("  CARRITO (PAGINADO)");
            Console.WriteLine("========================================");
            Console.WriteLine();
            ShowBudgetSummary();

            int totalItems = _cartView.Count;

            if (totalItems == 0)
            {
                Console.WriteLine("Tu carrito está vacío.");
                return;
            }

            int totalPages = GetTotalPages(totalItems, _cartItemsPerPage);

            if (_currentCartPage < 1)
            {
                _currentCartPage = 1;
            }
            if (_currentCartPage > totalPages)
            {
                _currentCartPage = totalPages;
            }

            int startIndex = (_currentCartPage - 1) * _cartItemsPerPage;
            int endIndex = Math.Min(startIndex + _cartItemsPerPage, totalItems);

            Console.WriteLine($"Página {_currentCartPage} de {totalPages} (Items {startIndex + 1}-{endIndex} de {totalItems})");
            Console.WriteLine();
            Console.WriteLine("# | Nombre                    | Precio    | Cantidad | Subtotal");
            Console.WriteLine("--+---------------------------+-----------+----------+----------");

            for (int i = startIndex; i < endIndex; i++)
            {
                Item item = _cartView[i];
                int quantity = Customer.GetQuantityInCart(item);
                decimal subtotal = item.Price * quantity;
                string name = Truncate(item.Name, 25);
                Console.WriteLine($"{i + 1,-2}| {name,-25} | {item.Price,9:C} | {quantity,8} | {subtotal,9:C}");
            }

            Console.WriteLine();
            Console.WriteLine($"Total del carrito: {Customer.GetCartTotal():C}");
        }

        // Navegar a la siguiente página del carrito
        private void GoToNextCartPage()
        {
            int totalItems = _cartView.Count;
            if (totalItems == 0) return;

            int totalPages = GetTotalPages(totalItems, _cartItemsPerPage);

            if (_currentCartPage < totalPages)
            {
                _currentCartPage++;
            }
            else
            {
                Console.WriteLine();
                Console.WriteLine("Ya estás en la última página.");
                PressEnterToContinue();
            }
        }

        // Navegar a la página anterior del carrito
        private void GoToPreviousCartPage()
        {
            if (_currentCartPage > 1)
            {
                _currentCartPage--;
            }
            else
            {
                Console.WriteLine();
                Console.WriteLine("Ya estás en la primera página.");
                PressEnterToContinue();
            }
        }

        // Ir a una página específica del carrito
        private void GoToCartPage()
        {
            int totalItems = _cartView.Count;
            if (totalItems == 0)
            {
                Console.WriteLine();
                Console.WriteLine("No hay páginas disponibles.");
                PressEnterToContinue();
                return;
            }

            int totalPages = GetTotalPages(totalItems, _cartItemsPerPage);

            Console.WriteLine();
            int page = InputHelper.GetIntInRange($"Ingresa el número de página (1-{totalPages}): ", 1, totalPages);
            _currentCartPage = page;
        }

        // Cambiar cantidad de ítems por página en el carrito
        private void ChangeCartItemsPerPage()
        {
            Console.WriteLine();
            int newSize = InputHelper.GetIntInRange("¿Cuántos ítems por página deseas ver? (1-10): ", 1, 10);
            _cartItemsPerPage = newSize;
            _currentCartPage = 1;
            Console.WriteLine();
            Console.WriteLine($"Tamaño de página actualizado a {_cartItemsPerPage} ítems.");
            PressEnterToContinue();
        }

        // Mostrar detalles de un ítem del carrito
        private void ShowCartItemDetails()
        {
            int totalItems = _cartView.Count;
            if (totalItems == 0)
            {
                Console.WriteLine();
                Console.WriteLine("No hay ítems en el carrito para ver detalles.");
                PressEnterToContinue();
                return;
            }

            Console.WriteLine();
            int itemNumber = InputHelper.GetIntInRange($"Ingresa el número del ítem (1-{totalItems}): ", 1, totalItems);
            Item selectedItem = _cartView[itemNumber - 1];
            int quantity = Customer.GetQuantityInCart(selectedItem);
            decimal subtotal = selectedItem.Price * quantity;

            Console.Clear();
            Console.WriteLine("========================================");
            Console.WriteLine("  DETALLES DEL PRODUCTO EN CARRITO");
            Console.WriteLine("========================================");
            Console.WriteLine();
            Console.WriteLine($"Nombre:              {selectedItem.Name}");
            Console.WriteLine($"Descripción:         {selectedItem.Description}");
            Console.WriteLine($"Precio unitario:     {selectedItem.Price:C}");
            Console.WriteLine($"Rating:              {selectedItem.Rating}/5");
            Console.WriteLine($"Fecha:               {selectedItem.Date:dd/MM/yyyy}");
            Console.WriteLine($"Cantidad en carrito: {quantity} unidades");
            Console.WriteLine($"Subtotal:            {subtotal:C}");
            Console.WriteLine();
            PressEnterToContinue("Presiona ENTER para regresar...");
        }

        // Remover o disminuir cantidad de un ítem del carrito
        private void RemoveOrDecreaseCartItem()
        {
            int totalItems = _cartView.Count;
            if (totalItems == 0)
            {
                Console.WriteLine();
                Console.WriteLine("El carrito está vacío. No hay nada que remover.");
                PressEnterToContinue();
                return;
            }

            Console.WriteLine();
            int itemNumber = InputHelper.GetIntInRange($"Ingresa el número del ítem a modificar (1-{totalItems}): ", 1, totalItems);
            Item selectedItem = _cartView[itemNumber - 1];
            int quantityInCart = Customer.GetQuantityInCart(selectedItem);

            Console.WriteLine();
            Console.WriteLine($"Producto: {selectedItem.Name}");
            Console.WriteLine($"Cantidad actual en carrito: {quantityInCart}");
            Console.WriteLine();

            int quantityToRemove = InputHelper.GetIntInRange($"¿Cuántas unidades quieres remover? (1-{quantityInCart}, 0 para cancelar): ", 0, quantityInCart);

            if (quantityToRemove == 0)
            {
                Console.WriteLine();
                Console.WriteLine("Operación cancelada.");
                PressEnterToContinue();
                return;
            }

            int newQuantity = quantityInCart - quantityToRemove;
            Customer.SetQuantityInCart(selectedItem, newQuantity);

            Console.WriteLine();
            Console.WriteLine($"Se removieron {quantityToRemove} unidad(es).");
            if (newQuantity > 0)
            {
                Console.WriteLine($"Cantidad actual en carrito: {newQuantity} unidad(es).");
            }
            else
            {
                Console.WriteLine("El producto fue eliminado completamente del carrito.");
            }
            PressEnterToContinue();
        }

        // Vaciar todo el carrito
        private void ClearCart()
        {
            if (Customer.Cart.Count == 0)
            {
                Console.WriteLine();
                Console.WriteLine("El carrito ya está vacío.");
                PressEnterToContinue();
                return;
            }

            Console.WriteLine();
            bool confirmed = InputHelper.GetYesNo("¿Seguro que quieres vaciar todo el carrito? (S/N): ");

            if (confirmed)
            {
                Customer.Cart.Clear();
                _cartView.Clear();
                _currentCartPage = 1;
                Console.WriteLine();
                Console.WriteLine("El carrito ha sido vaciado completamente.");
            }
            else
            {
                Console.WriteLine();
                Console.WriteLine("Operación cancelada. El carrito no fue modificado.");
            }

            PressEnterToContinue();
        }
    }
}
