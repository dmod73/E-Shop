using System;
using System.Collections.Generic;
using EShopSimulator.Models;

namespace EShopSimulator.Services
{
    public partial class EShop
    {
        // Campos compartidos
        public Customer Customer { get; private set; }
        public Dictionary<Item, int> Inventory { get; private set; }

        // Constructor
        public EShop()
        {
            Inventory = new Dictionary<Item, int>();
        }

        // Método principal de inicio
        public void Start()
        {
            ShowWelcomeScreen();
            SetupCustomerBudget();
            InitializeInventory();
            RunMainMenu();
        }

        // Pantalla de bienvenida
        private void ShowWelcomeScreen()
        {
            Console.Clear();
            Console.WriteLine("========================================");
            Console.WriteLine("  BIENVENIDO A E-SHOP");
            Console.WriteLine("========================================");
            Console.WriteLine();
            Console.WriteLine("Tu tienda online de confianza donde podrás:");
            Console.WriteLine("- Establecer tu presupuesto de compra");
            Console.WriteLine("- Explorar nuestro catálogo de productos");
            Console.WriteLine("- Agregar artículos a tu carrito de compras");
            Console.WriteLine("- Realizar tu compra de forma rápida y segura");
            Console.WriteLine();
            PressEnterToContinue();
        }

        // Configuración del presupuesto del cliente
        private void SetupCustomerBudget()
        {
            while (true)
            {
                Console.Clear();
                Console.WriteLine("========================================");
                Console.WriteLine("  CONFIGURACIÓN DE PRESUPUESTO");
                Console.WriteLine("========================================");
                Console.WriteLine();

                decimal budget = InputHelper.GetDecimalInRange(
                    "Ingresa tu presupuesto inicial (1 - 100000): ",
                    1,
                    100000
                );

                Console.WriteLine();
                Console.WriteLine($"Has ingresado: {budget:C}");
                Console.WriteLine();

                bool confirmed = InputHelper.GetYesNo("¿Deseas usar este presupuesto? (S/N): ");

                if (confirmed)
                {
                    Customer = new Customer(budget);
                    Console.WriteLine();
                    Console.WriteLine("¡Presupuesto configurado correctamente!");
                    PressEnterToContinue();
                    break;
                }
                else
                {
                    Console.WriteLine();
                    Console.WriteLine("Vamos a intentarlo de nuevo...");
                    PressEnterToContinue();
                }
            }
        }

        // Menú principal
        private void RunMainMenu()
        {
            while (true)
            {
                Console.Clear();
                Console.WriteLine("========================================");
                Console.WriteLine("  MENÚ PRINCIPAL");
                Console.WriteLine("========================================");
                Console.WriteLine();
                ShowBudgetSummary();
                Console.WriteLine("----------------------------------------");
                Console.WriteLine("1) Ver inventario (paginado)");
                Console.WriteLine("2) Ver carrito");
                Console.WriteLine("3) Checkout");
                Console.WriteLine("4) Ver resumen del cliente");
                Console.WriteLine("5) Salir");
                Console.WriteLine("----------------------------------------");
                Console.WriteLine();

                int option = InputHelper.GetIntInRange("Selecciona una opción (1-5): ", 1, 5);

                switch (option)
                {
                    case 1:
                        RunInventoryMenu();
                        break;
                    case 2:
                        RunCartMenu();
                        break;
                    case 3:
                        if (RunCheckout())
                        {
                            return;
                        }
                        break;
                    case 4:
                        ShowCustomerSummary();
                        break;
                    case 5:
                        if (ConfirmExit())
                        {
                            Console.WriteLine();
                            Console.WriteLine("¡Gracias por usar E-Shop Simulator!");
                            Console.WriteLine("Presiona cualquier tecla para salir...");
                            Console.ReadKey();
                            return;
                        }
                        break;
                }
            }
        }

        // Resumen del cliente
        private void ShowCustomerSummary()
        {
            Console.Clear();
            Console.WriteLine("========================================");
            Console.WriteLine("  RESUMEN DEL CLIENTE");
            Console.WriteLine("========================================");
            Console.WriteLine();
            ShowBudgetSummary();

            int totalItems = 0;
            foreach (var cartEntry in Customer.Cart)
            {
                totalItems += cartEntry.Value;
            }

            Console.WriteLine($"Productos en el carrito: {totalItems}");
            Console.WriteLine();
            PressEnterToContinue("Presiona ENTER para regresar al menú...");
        }

        // Confirmar salida
        private bool ConfirmExit()
        {
            Console.WriteLine();
            return InputHelper.GetYesNo("¿Estás seguro de que deseas salir? (S/N): ");
        }

        // ========== MÉTODOS HELPER ==========

        // Muestra el resumen de presupuesto
        private void ShowBudgetSummary()
        {
            Console.WriteLine($"Presupuesto Original: {Customer.OriginalBudget:C}");
            Console.WriteLine($"Presupuesto Actual:   {Customer.CurrentBudget:C}");
            Console.WriteLine($"Total del Carrito:    {Customer.GetCartTotal():C}");
            Console.WriteLine($"Balance Disponible:   {Customer.GetBalance():C}");
            Console.WriteLine();
        }

        // Pausa estándar con mensaje personalizable
        private void PressEnterToContinue(string message = "Presiona ENTER para continuar...")
        {
            Console.WriteLine();
            Console.Write(message);
            Console.ReadLine();
        }

        // Calcula el número total de páginas
        private int GetTotalPages(int totalItems, int itemsPerPage)
        {
            if (itemsPerPage <= 0) return 1;
            return (int)Math.Ceiling(totalItems / (double)itemsPerPage);
        }

        // Trunca texto si excede el límite
        private string Truncate(string text, int maxLength)
        {
            if (text.Length <= maxLength)
            {
                return text;
            }
            return text.Substring(0, maxLength - 3) + "...";
        }
    }
}
