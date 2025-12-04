using System;
using System.Globalization;

namespace EShopSimulator.Services
{
    public static class InputHelper
    {
        public static decimal GetDecimalInRange(string prompt, decimal min, decimal max)
        {
            while (true)
            {
                Console.Write(prompt);
                string input = Console.ReadLine();

                if (decimal.TryParse(input, NumberStyles.Any, CultureInfo.InvariantCulture, out decimal result))
                {
                    if (result >= min && result <= max)
                    {
                        return result;
                    }
                    else
                    {
                        Console.WriteLine($"El valor debe estar entre {min:C} y {max:C}. Intenta de nuevo.");
                    }
                }
                else
                {
                    Console.WriteLine("Entrada inválida. Por favor escribe un número.");
                }
            }
        }

        public static int GetIntInRange(string prompt, int min, int max)
        {
            while (true)
            {
                Console.Write(prompt);
                string input = Console.ReadLine();

                if (int.TryParse(input, out int result))
                {
                    if (result >= min && result <= max)
                    {
                        return result;
                    }
                    else
                    {
                        Console.WriteLine($"El valor debe estar entre {min} y {max}. Intenta de nuevo.");
                    }
                }
                else
                {
                    Console.WriteLine("Entrada inválida. Por favor escribe un número entero.");
                }
            }
        }

        public static bool GetYesNo(string prompt)
        {
            while (true)
            {
                Console.Write(prompt);
                string input = Console.ReadLine();

                if (string.IsNullOrEmpty(input))
                {
                    Console.WriteLine("Opción inválida. Usa S (sí) o N (no).");
                    continue;
                }

                char response = char.ToUpper(input[0]);

                if (response == 'S' || response == 'Y')
                {
                    return true;
                }
                else if (response == 'N')
                {
                    return false;
                }
                else
                {
                    Console.WriteLine("Opción inválida. Usa S (sí) o N (no).");
                }
            }
        }

        public static string GetNonEmptyString(string prompt)
        {
            while (true)
            {
                Console.Write(prompt);
                string input = Console.ReadLine();

                if (!string.IsNullOrWhiteSpace(input))
                {
                    return input.Trim();
                }

                Console.WriteLine("La entrada no puede estar vacía. Por favor intenta de nuevo.");
            }
        }
    }
}
