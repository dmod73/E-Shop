using System;
using System.Collections.Generic;
using EShopSimulator.Models;

namespace EShopSimulator.Services
{
    public partial class EShop
    {
        // Campos relacionados con el checkout y cupones
        private decimal _checkoutDiscount = 0m;
        private Dictionary<string, decimal> _coupons = new Dictionary<string, decimal>
        {
            { "DESC10", 0.10m },
            { "VIP20", 0.20m },
            { "AHORRO15", 0.15m },
            { "SUPER25", 0.25m },
            { "BIENVENIDA", 0.05m }
        };
        private bool _welcomeCouponShown = false;

        // Mostrar cupón de bienvenida
        private void ShowWelcomeCoupon()
        {
            if (!_welcomeCouponShown)
            {
                Console.WriteLine();
                Console.WriteLine("╔════════════════════════════════════════╗");
                Console.WriteLine("║  🎁 CUPÓN DE BIENVENIDA 🎁             ║");
                Console.WriteLine("╚════════════════════════════════════════╝");
                Console.WriteLine();
                Console.WriteLine("¡Felicidades! Tienes disponible un cupón de bienvenida.");
                Console.WriteLine();

                bool showCode = InputHelper.GetYesNo("¿Deseas ver el código del cupón de bienvenida? (S/N): ");

                if (showCode)
                {
                    Console.WriteLine();
                    Console.WriteLine("╔════════════════════════════════════════╗");
                    Console.WriteLine("║  Código del cupón: BIENVENIDA          ║");
                    Console.WriteLine("║  Descuento: 5%                         ║");
                    Console.WriteLine("╚════════════════════════════════════════╝");
                    Console.WriteLine();
                    Console.WriteLine("Puedes usar este código cuando te preguntemos");
                    Console.WriteLine("si tienes un cupón de descuento.");
                    Console.WriteLine();
                }

                _welcomeCouponShown = true;
            }
        }

        // Proceso de checkout
        private bool RunCheckout()
        {
            if (Customer == null)
            {
                Console.WriteLine();
                Console.WriteLine("Error: No hay información de cliente disponible.");
                PressEnterToContinue();
                return false;
            }

            if (Customer.Cart.Count == 0)
            {
                Console.Clear();
                Console.WriteLine("========================================");
                Console.WriteLine("  CHECKOUT");
                Console.WriteLine("========================================");
                Console.WriteLine();
                Console.WriteLine("Tu carrito está vacío. No hay nada para hacer checkout.");
                PressEnterToContinue();
                return false;
            }

            decimal total = Customer.GetCartTotal();
            decimal budgetActual = Customer.CurrentBudget;
            decimal balanceDespues = budgetActual - total;

            Console.Clear();
            Console.WriteLine("========================================");
            Console.WriteLine("  RESUMEN DE CHECKOUT");
            Console.WriteLine("========================================");
            Console.WriteLine();

            Console.WriteLine("Productos en tu carrito:");
            Console.WriteLine();
            Console.WriteLine("# | Nombre                    | Precio    | Cantidad | Subtotal");
            Console.WriteLine("--+---------------------------+-----------+----------+----------");

            int index = 1;
            foreach (var cartEntry in Customer.Cart)
            {
                Item item = cartEntry.Key;
                int quantity = cartEntry.Value;
                decimal subtotal = item.Price * quantity;
                string name = Truncate(item.Name, 25);
                Console.WriteLine($"{index,-2}| {name,-25} | {item.Price,9:C} | {quantity,8} | {subtotal,9:C}");
                index++;
            }

            Console.WriteLine();
            Console.WriteLine("========================================");
            Console.WriteLine($"Presupuesto Original:          {Customer.OriginalBudget:C}");
            Console.WriteLine($"Presupuesto Actual:            {budgetActual:C}");
            Console.WriteLine($"Total del Carrito:             {total:C}");
            Console.WriteLine($"Balance después del checkout:  {balanceDespues:C}");
            Console.WriteLine("========================================");
            Console.WriteLine();

            if (total <= 0)
            {
                Console.WriteLine("El total de tu carrito es 0. No hay nada que cobrar.");
                PressEnterToContinue();
                return false;
            }

            _checkoutDiscount = 0m;
            decimal totalConDescuento = total;
            string couponApplied = "";

            ShowWelcomeCoupon();

            bool hasCoupon = InputHelper.GetYesNo("¿Tienes un cupón de descuento? (S/N): ");

            if (hasCoupon)
            {
                Console.WriteLine();
                string couponCode = InputHelper.GetNonEmptyString("Ingresa el código de tu cupón: ");
                couponCode = couponCode.ToUpper();

                if (_coupons.ContainsKey(couponCode))
                {
                    _checkoutDiscount = _coupons[couponCode];
                    decimal descuentoMonto = total * _checkoutDiscount;
                    totalConDescuento = total - descuentoMonto;
                    couponApplied = couponCode;

                    Console.WriteLine();
                    Console.WriteLine("========================================");
                    Console.WriteLine("✅ CUPÓN APLICADO EXITOSAMENTE");
                    Console.WriteLine("========================================");
                    Console.WriteLine($"Cupón:                {couponCode}");
                    Console.WriteLine($"Descuento:            {_checkoutDiscount * 100}%");
                    Console.WriteLine($"Total original:       {total:C}");
                    Console.WriteLine($"Monto de descuento:   -{descuentoMonto:C}");
                    Console.WriteLine($"Nuevo total:          {totalConDescuento:C}");
                    Console.WriteLine("========================================");
                }
                else
                {
                    Console.WriteLine();
                    Console.WriteLine("❌ Cupón inválido. No se aplicará descuento.");
                }
            }

            Console.WriteLine();
            decimal balanceConDescuento = budgetActual - totalConDescuento;
            Console.WriteLine($"Balance después del checkout: {balanceConDescuento:C}");
            Console.WriteLine();

            if (totalConDescuento > budgetActual)
            {
                Console.WriteLine("❌ ERROR: No puedes completar la compra.");
                Console.WriteLine($"El total ({totalConDescuento:C}) excede tu presupuesto actual ({budgetActual:C}).");
                Console.WriteLine();
                Console.WriteLine("Por favor, elimina algunos artículos del carrito antes de intentar de nuevo.");
                PressEnterToContinue();
                _checkoutDiscount = 0m;
                return false;
            }

            Console.WriteLine();
            bool confirm = InputHelper.GetYesNo("¿Deseas confirmar el checkout por este total? (S/N): ");

            if (!confirm)
            {
                Console.WriteLine();
                Console.WriteLine("Checkout cancelado. No se han realizado cambios.");
                PressEnterToContinue();
                _checkoutDiscount = 0m;
                return false;
            }

            foreach (var cartEntry in Customer.Cart)
            {
                Item item = cartEntry.Key;
                int quantityInCart = cartEntry.Value;
                if (!Inventory.ContainsKey(item))
                {
                    Console.WriteLine();
                    Console.WriteLine($"❌ ERROR: El artículo '{item.Name}' no existe en el inventario.");
                    Console.WriteLine("No se han realizado cambios.");
                    PressEnterToContinue();
                    _checkoutDiscount = 0m;
                    return false;
                }

                int stockDisponible = Inventory[item];
                if (stockDisponible < quantityInCart)
                {
                    Console.WriteLine();
                    Console.WriteLine($"❌ ERROR: No hay suficiente inventario para el artículo '{item.Name}'.");
                    Console.WriteLine($"Stock disponible: {stockDisponible}, Cantidad en carrito: {quantityInCart}");
                    Console.WriteLine("No se han realizado cambios.");
                    PressEnterToContinue();
                    _checkoutDiscount = 0m;
                    return false;
                }
            }

            foreach (var cartEntry in Customer.Cart)
            {
                Item item = cartEntry.Key;
                int quantityInCart = cartEntry.Value;
                Inventory[item] -= quantityInCart;
            }

            Customer.CurrentBudget -= totalConDescuento;
            Customer.Cart.Clear();
            _cartView.Clear();
            _currentCartPage = 1;

            Console.WriteLine();
            Console.WriteLine("========================================");
            Console.WriteLine("✅ CHECKOUT REALIZADO CON ÉXITO");
            Console.WriteLine("========================================");
            Console.WriteLine();
            if (!string.IsNullOrEmpty(couponApplied))
            {
                Console.WriteLine($"Cupón aplicado:      {couponApplied} ({_checkoutDiscount * 100}% descuento)");
                Console.WriteLine($"Total original:      {total:C}");
                Console.WriteLine($"Descuento:           -{total * _checkoutDiscount:C}");
            }
            Console.WriteLine($"Total cobrado:       {totalConDescuento:C}");
            Console.WriteLine($"Tu nuevo presupuesto actual es: {Customer.CurrentBudget:C}");
            Console.WriteLine();

            _checkoutDiscount = 0m;

            bool continueShopping = InputHelper.GetYesNo("¿Deseas seguir comprando? (S/N): ");

            if (continueShopping)
            {
                Console.WriteLine();
                Console.WriteLine("Perfecto, regresando al menú principal...");
                PressEnterToContinue();
                return false;
            }
            else
            {
                Console.WriteLine();
                Console.WriteLine("========================================");
                Console.WriteLine("Gracias por comprar en E-Shop Simulator.");
                Console.WriteLine("¡Hasta luego!");
                Console.WriteLine("========================================");
                Console.WriteLine();
                Console.WriteLine("Presiona cualquier tecla para salir...");
                Console.ReadKey();
                return true;
            }
        }
    }
}
